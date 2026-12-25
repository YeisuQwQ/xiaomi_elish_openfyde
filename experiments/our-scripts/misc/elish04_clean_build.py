import gzip
import json
import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c
from run_elish_r150_display_probe import record

WORK = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
SOURCE = c.SOURCE
BOARD = c.BOARD
BOARD_SHA = c.BOARD_SHA
RUNTIME_DTB = c.BASE/'runtime-fdt-20261224-014723/runtime.dtb'
RUNTIME_SHA = '21ad682d0cfe43e56ea4c491017cc29a7b6ebcf78e63c1c5e36920e7468a211c'

E04_C = r"""#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/io.h>
#include <linux/mutex.h>
#include <linux/proc_fs.h>
#include <linux/uaccess.h>
#include <linux/string.h>

#define E04_PHYS 0xb0000000UL
#define E04_SIZE 0x100000UL
#define E04_SIG  0x43474244U

static char *e04_base;
static unsigned int e04_used;
static DEFINE_MUTEX(e04_lock);

static void e04_barrier(void)
{
	unsigned long ctr, line, p, end = (unsigned long)e04_base + e04_used + 16;
	asm volatile("mrs %0, ctr_el0" : "=r"(ctr));
	line = 4UL << ((ctr >> 16) & 0xf);
	for (p = (unsigned long)e04_base & ~(line - 1); p < end; p += line)
		asm volatile("dc cvac, %0" :: "r"(p) : "memory");
	asm volatile("dsb sy\n\tisb" ::: "memory");
}

static void e04_put_locked(const char *src, size_t len)
{
	size_t i, cap = E04_SIZE - 32;
	unsigned int sig = E04_SIG, zero = 0, used;
	if (len == 0) return;
	if (e04_used + len + 1 > cap) return;
	for (i = 0; i < len; i++) {
		char ch = src[i];
		if (ch == '\r') continue;
		e04_base[12 + e04_used] = (ch == '\n' || (ch >= 32 && ch <= 126)) ? ch : ' ';
		e04_used++;
	}
	e04_base[12 + e04_used++] = '\n';
	used = e04_used;
	memcpy(e04_base + 4, &zero, 4);
	memcpy(e04_base + 8, &used, 4);
	memcpy(e04_base, &sig, 4);
	e04_barrier();
}

static ssize_t e04_write(struct file *file, const char __user *ubuf,
				 size_t len, loff_t *ppos)
{
	char buf[512];
	size_t n = min_t(size_t, len, sizeof(buf) - 1);
	if (copy_from_user(buf, ubuf, n))
		return -EFAULT;
	buf[n] = 0;
	mutex_lock(&e04_lock);
	e04_put_locked(buf, n);
	mutex_unlock(&e04_lock);
	return (ssize_t)n;
}

static const struct proc_ops e04_ops = {
	.proc_write = e04_write,
};

static int __init e04mark_init(void)
{
	unsigned int sig = E04_SIG, zero = 0;
	e04_base = memremap(E04_PHYS, E04_SIZE, MEMREMAP_WB);
	if (!e04_base)
		return -ENOMEM;
	mutex_lock(&e04_lock);
	e04_used = 0;
	memset(e04_base + 12, 0, 65536);
	memcpy(e04_base, &sig, 4);
	memcpy(e04_base + 4, &zero, 4);
	memcpy(e04_base + 8, &zero, 4);
	e04_barrier();
	mutex_unlock(&e04_lock);
	if (!proc_create("e04mark", 0200, NULL, &e04_ops))
		return -ENOENT;
	mutex_lock(&e04_lock);
	e04_put_locked("E04 LATE-INITCALL ok", 20);
	mutex_unlock(&e04_lock);
	return 0;
}
late_initcall(e04mark_init);
"""



def check_pristine(rel):
    b.require(subprocess.run(['git', '-C', str(SOURCE), 'diff', '--quiet', 'HEAD', '--', rel], timeout=30).returncode == 0,
              f'original SOURCE file not pristine: {rel}')


def restore_files():
    files = ['arch/arm64/kernel/setup.c', 'arch/arm64/kernel/head.S', 'arch/arm64/mm/proc.S',
             'arch/arm64/kernel/pi/map_kernel.c', 'arch/arm64/kernel/Makefile',
             'arch/arm64/mm/init.c', 'arch/arm64/include/asm/kernel-pgtable.h', 'init/main.c', 'mm/memblock.c', 'kernel/reboot.c', 'mm/page_alloc.c']
    for rel in files:
        check_pristine(rel)
        shutil.copy2(SOURCE/rel, WORK/rel)
    for rel in files:
        if not rel.endswith('kernel-pgtable.h'):
            os.utime(WORK/rel, None)
    stale = WORK/'arch/arm64/kernel/elish_dtb.S'
    if stale.exists():
        stale.unlink()


def patch_kernel():
    (WORK/'arch/arm64/kernel/e04mark.c').write_text(E04_C)
    mk = WORK/'arch/arm64/kernel/Makefile'
    if 'e04mark.o' not in mk.read_text():
        mk.write_text(mk.read_text() + '\nobj-y += e04mark.o\n')
    init_c = WORK/'arch/arm64/mm/init.c'
    text = init_c.read_text()
    anchor = '\t/*\n\t * Register the kernel text, kernel data, initrd, and initial'
    b.require(text.count(anchor) == 1, 'init.c anchor')
    text = text.replace(anchor, '\tmemblock_reserve(0xb0000000UL, 0x400000UL);\n\n' + anchor)
    pois = '\tfree_reserved_area(lm_init_begin, lm_init_end,\n\t\t\t   POISON_FREE_INITMEM, "unused kernel");'
    b.require(text.count(pois) == 1, 'free_initmem poison call anchor missing')
    text = text.replace(pois, '\tfree_reserved_area(lm_init_begin, lm_init_end,\n\t\t\t   -1, "unused kernel");')
    init_c.write_text(text)

    traps_c = WORK/'arch/arm64/kernel/traps.c'
    shutil.copy2(SOURCE/'arch/arm64/kernel/traps.c', traps_c)
    os.utime(traps_c, None)
    tt = traps_c.read_text()
    if 'try_emulate_rcpc_load' not in tt:
        h = Path('/mnt/e/AI2/tmp/elish04_rcpc_emul.c').read_text()
        a = 'void do_el0_undef(struct pt_regs *regs, unsigned long esr)'
        b.require(a in tt, 'do_el0_undef anchor')
        tt = tt.replace(a, h + '\n' + a, 1)
        mrs = '\tif (try_emulate_mrs(regs, insn))'
        b.require(mrs in tt, 'mrs anchor')
        tt = tt.replace(mrs, '\tif (try_emulate_rcpc_load(regs, insn))\n\t\treturn;\n\n' + mrs, 1)
        traps_c.write_text(tt)


def fdt_words(path, node, prop):
    r = subprocess.run(['fdtget', '-tx', str(path), node, prop], capture_output=True, text=True, timeout=15)
    return r.stdout.strip() if r.returncode == 0 else ''


def fdt_put_reg(path, node, reg_str):
    words = reg_str.split()
    b.require(words, 'empty reg')
    b.run(['fdtput', '-tx', str(path), node, 'reg', *words])
    back = fdt_words(path, node, 'reg')
    b.require(back.split() == words, f'reg readback mismatch: {back} != {reg_str}')


def build_dtb(dst):
    b.pin(BOARD, BOARD_SHA)
    b.pin(RUNTIME_DTB, RUNTIME_SHA)
    shutil.copyfile(BOARD, dst)
    mem_nodes = []
    for child in b.run(['fdtget', '-l', dst, '/']).splitlines():
        dev = subprocess.run(['fdtget', '-ts', str(dst), '/' + child, 'device_type'], capture_output=True, text=True)
        if dev.returncode == 0 and dev.stdout.strip() == 'memory':
            mem_nodes.append('/' + child)
    b.require(len(mem_nodes) == 1, f'expected one memory node, got {mem_nodes}')
    memreg = fdt_words(RUNTIME_DTB, '/memory', 'reg')
    fdt_put_reg(dst, mem_nodes[0], memreg)
    ramoops = '/reserved-memory/ramoops@b0000000'
    props = b.run(['fdtget', '-p', dst, ramoops]).splitlines()
    if 'compatible' in props:
        b.run(['fdtput', '-d', dst, ramoops, 'compatible'])
    b.require('compatible' not in b.run(['fdtget', '-p', dst, ramoops]).splitlines(), 'ramoops still matches driver')
    b.require('reg' in b.run(['fdtget', '-p', dst, ramoops]).splitlines(), 'ramoops reserve reg missing')

    existing = set()
    for child in b.run(['fdtget', '-l', dst, '/reserved-memory']).splitlines():
        try:
            reg = fdt_words(dst, '/reserved-memory/' + child, 'reg')
            if reg:
                existing.add(reg)
        except RuntimeError:
            pass
    added = 0
    for i, child in enumerate(b.run(['fdtget', '-l', RUNTIME_DTB, '/reserved-memory']).splitlines()):
        reg = fdt_words(RUNTIME_DTB, '/reserved-memory/' + child, 'reg')
        if not reg:
            continue
        words = [int(x, 16) for x in reg.split()]
        if len(words) != 4:
            continue
        base = (words[0] << 32) | words[1]
        size = (words[2] << 32) | words[3]
        if size == 0 or (base < 0xb0400000 and base + size > 0xb0000000):
            continue
        if reg in existing:
            continue
        node = f'/reserved-memory/rt-rsv-{i}-{base:x}'
        b.run(['fdtput', '-c', dst, node])
        fdt_put_reg(dst, node, reg)
        b.run(['fdtput', dst, node, 'no-map'])
        existing.add(reg)
        added += 1

    for node in ('/soc@0/ufshc@1d84000', '/soc@0/mmc@8804000'):
        b.run(['fdtput', '-ts', dst, node, 'status', 'disabled'])
        b.require(b.run(['fdtget', dst, node, 'status']).strip() == 'disabled', 'storage node not disabled')
    b.require(fdt_words(dst, mem_nodes[0], 'reg').split() == memreg.split() and len(memreg.split()) == 8, 'memory reg not 8 words')
    return mem_nodes[0], memreg, added


def make_initramfs(work, out_dir):
    init_bin = work/'stage0-init'
    b.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-march=armv8.2-a+norcpc', '-Wall', '-Wextra', '-Werror',
           '-fstack-protector-strong', '-D_FORTIFY_SOURCE=2', '-Wl,-z,relro,-z,now', '-s',
           b.TOOLS/'elish04_clean_stage0.c', '-o', init_bin], log=work/'compile-init.log')
    b.require(not b.elf_deps(init_bin), 'stage0 init not static')
    index = json.loads((b.OUT/'build-hsdid__z/payload.json').read_text())['files']
    fw = ('lib/firmware/qcom/a650_sqe.fw', 'lib/firmware/qcom/a650_gmu.bin',
          'lib/firmware/qcom/sm8250/xiaomi/elish/a650_zap.mbn', 'lib/firmware/novatek/nt36523-csot.bin')
    dirs = {'dev'} | {str(sub) for item in fw for sub in Path(item).parents if sub != Path('.')}
    data = bytearray()
    ino = 1
    for name in sorted(dirs):
        data += record(ino, name, 0o40755)
        ino += 1
    for name, maj, mino in [('dev/console', 5, 1), ('dev/kmsg', 1, 11), ('dev/null', 1, 3)]:
        data += record(ino, name, 0o20600, rdev=(maj, mino))
        ino += 1
    data += record(ino, 'init', 0o100755, init_bin.read_bytes())
    ino += 1
    for item in fw:
        src = c.SCRATCH/item
        b.pin(src, index[item]['sha256'])
        data += record(ino, item, 0o100644, src.read_bytes())
        ino += 1
    data += record(0, 'TRAILER!!!', 0)
    gz = work/'stage0.cpio.gz'
    gz.write_bytes(gzip.compress(bytes(data), compresslevel=6, mtime=0))
    return gz


def main():
    out = Path(tempfile.mkdtemp(prefix='clean-stage0-', dir=c.BASE))
    print('OUT', out, flush=True)
    restore_files()
    patch_kernel()
    gz = make_initramfs(out, out)
    env = {**os.environ, 'LC_ALL': 'C'}
    for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
        env.pop(k, None)
    cfg_path = WORK/'.config'
    b.run([WORK/'scripts/config', '--file', cfg_path, '--set-str', 'INITRAMFS_SOURCE', str(gz)], cwd=WORK)
    build_args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
    b.run([*build_args, 'olddefconfig'], cwd=WORK, env=env, log=out/'configure.log')
    cfg = c.cfg(cfg_path.read_text())
    must_y = ('CMDLINE_FORCE', 'INITRAMFS_FORCE', 'PSTORE_CONSOLE')
    must_n = ('SCSI_UFSHCD', 'SCSI_UFS_QCOM', 'SCSI_UFSHCD_PLATFORM', 'MMC', 'USB_STORAGE', 'USB_UAS',
              'BLK_DEV_NVME', 'BOOT_CONFIG', 'BLK_DEV_RAM')
    b.require(all(cfg.get(k) == 'y' for k in must_y) and all(cfg.get(k, 'n') == 'n' for k in must_n), 'config guard')
    b.require(cfg.get('CMDLINE') == json.dumps(c.CMDLINE), 'CMDLINE mismatch')
    b.require(cfg.get('RANDOMIZE_BASE') == 'y' and cfg.get('SECURITY_SELINUX') == 'y', 'unexpected feature change')
    log = out/'build.log'
    with log.open('w') as f:
        subprocess.run([*build_args, '-j8', 'Image'], cwd=WORK, env=env, stdin=subprocess.DEVNULL,
                       stdout=f, stderr=subprocess.STDOUT, check=True, timeout=7200)
    image = out/'Image-clean'
    shutil.copyfile(WORK/'arch/arm64/boot/Image', image)
    dtb = out/'elish-csot-hybrid.dtb'
    mem_node, memreg, added = build_dtb(dtb)
    b.require((WORK/'usr/initramfs_inc_data').read_bytes() == gz.read_bytes(), 'initramfs inc mismatch')
    raw = image.read_bytes()
    b.require(gz.read_bytes() in raw, 'built-in initramfs not in Image')
    b.require(b'ELISH04-EARLY-KERNEL-ENTRY' not in raw and b'elish04_select_fdt' not in raw, 'old experimental code still present')

    rd = gz.read_bytes()
    header = struct.pack('<8s9I1536s', b'ANDROID!', len(raw), len(rd), 503318076, 1580, 0, 0, 0, 0, 3, c.CMDLINE.encode())
    align = lambda d: d + bytes(-len(d) % 4096)
    pkg = out/'elish04-clean-TEMP-ONLY.img'
    with pkg.open('xb') as f:
        for d in (header, raw, rd):
            f.write(align(d))

    manifest = {
        'scope': 'clean mainline diagnostic with real-memory hybrid DTB; no DTB swap, no block storage drivers',
        'real_device_tested': False, 'authorized_to_flash': False,
        'config_guards': {k: cfg.get(k) for k in must_y + must_n},
        'hybrid_memory_node': mem_node, 'hybrid_memory_reg': memreg,
        'runtime_reserved_regions_added': added,
        'embedded_dtb_sha256': b.sha(dtb), 'ramdisk_sha256': b.sha(gz),
        'outputs': {p.name: {'bytes': p.stat().st_size, 'sha256': b.sha(p)} for p in (image, dtb, pkg, gz)},
    }
    (out/'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == '__main__':
    main()
