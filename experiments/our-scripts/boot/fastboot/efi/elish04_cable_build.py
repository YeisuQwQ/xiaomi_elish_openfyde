import gzip
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

import elish04_build as b
from run_elish_r150_display_probe import record


NATIVE = b.LAB.parent/'native-d-build'
NATIVE_UUID = '5f6064ee-d6fe-43ed-8441-fba4a8476204'
BASE = b.TOOLS/'elish-r150-cable'
SOURCE = b.PROJECT/'build/linux-src'
GIT = 'd984cb33081aba3bdbc88404b7899bad1b863d2b'
DIFF_SHA = 'f89cbb0ed63f586b77deb07962e8e789c5c631019a8e02d19184d84577042c38'
CONFIG_SHA = '6cc7c5173bcfc1c096c0200f7ee7ccf3e2d38944694156133dff2aadd9642c6d'
BOARD = b.KERNEL.with_name('elish-csot.dtb')
BOARD_SHA = '3d93e70a7af5206111847e76e3ac5e08b30336f8ada1b3622c7a49f36d92c997'
SCRATCH = b.LAB/'c04-build.ips_8n65/tree'
PAYLOAD = b.OUT/'build-hsdid__z/payload.json'
PAYLOAD_SHA = '1fa5964975a6394ca7efac348ba72ff6f30dc3a4edf7e7d04a976222547434fa'
MARKER = 'elish04,ram-diagnostic'
VALUE = 'c04-cable-stage0'
RAMOOPS = '/reserved-memory/ramoops@b0000000'
RECOVERY_LAYOUT = {'record-size':0, 'console-size':0x200000, 'pmsg-size':0x200000, 'ftrace-size':0, 'ecc-size':0, 'mem-type':0}
CMDLINE = ('root=/dev/ram0 rootfstype=ramfs ro rdinit=/init init=/elish04-no-disk-root '
           'console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off panic=0 '
           'clk_ignore_unused pd_ignore_unused raid=noautodetect')
BLOCK_OFF = ('SCSI_UFSHCD', 'SCSI_UFS_QCOM', 'SCSI_UFSHCD_PLATFORM', 'USB_STORAGE', 'USB_UAS', 'BLK_DEV_NVME', 'MMC')
BUILD = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
FIRMWARE = ('lib/firmware/qcom/a650_sqe.fw', 'lib/firmware/qcom/a650_gmu.bin',
            'lib/firmware/qcom/sm8250/xiaomi/elish/a650_zap.mbn')


def cfg(data):
    on = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', data, re.M))
    return dict.fromkeys(re.findall(r'^# CONFIG_(\w+) is not set$', data, re.M), 'n') | on


def embedded(img):
    data = img.read_bytes()
    off = data.index(b'IKCFG_ST') + 8
    return gzip.decompress(data[off:data.index(b'IKCFG_ED', off)]).decode()


def safe_tree(work):
    source = work/'linux-src'
    b.require(not source.exists() and work.parent == NATIVE and work.resolve() == work, source)
    source.mkdir()
    omit = {'vmlinux', 'vmlinux.unstripped', 'vmlinux.o'}
    copies = [p for p in sorted(SOURCE.iterdir()) if p.name not in omit]
    b.run(['cp', '-ax', '--reflink=auto', '--', *copies, source], timeout=600, log=work/'copy.log')
    b.require(source.resolve(strict=True) == source and not (source/'.config').samefile(SOURCE/'.config'), source)
    b.pin(source/'.config', CONFIG_SHA)
    b.pin(source/'arch/arm64/boot/Image', b.KERNEL_HASH)
    b.require(b.run(['git', '-C', source, 'rev-parse', 'HEAD']).strip() == GIT, 'copied git revision')
    patch = subprocess.check_output(['git', '-C', source, '-c', 'core.checkStat=minimal', '-c', 'core.trustctime=false',
                                     'diff', '--no-ext-diff', '--binary', 'HEAD'], timeout=600)
    b.require(hashlib.sha256(patch).hexdigest() == DIFF_SHA, 'copied source patch')
    return source


def gate(source):
    file = source/'arch/arm64/kernel/setup.c'
    body = file.read_text()
    anchor = '\nstatic void __init request_standard_resources(void)'
    check = '\n'.join([
        '', 'static bool __init elish04_storage_disabled(const char *path)', '{',
        '\tint offset = fdt_path_offset(initial_boot_params, path);',
        '\tint size = 0;',
        '\tconst char *status;',
        '\tif (offset < 0) return false;',
        '\tstatus = fdt_getprop(initial_boot_params, offset, "status", &size);',
        '\treturn status && size == sizeof("disabled") && !memcmp(status, "disabled", size);', '}',
        '', 'static void __init elish04_check_fdt(void)', '{',
        '\tunsigned long root = of_get_flat_dt_root();',
        '\tconst char *model = of_flat_dt_get_machine_name();',
        '\tconst char *mark;', '\tint size = 0;',
        '\tbool virt = of_flat_dt_is_compatible(root, "linux,dummy-virt");',
        f'\tmark = of_get_flat_dt_prop(root, "{MARKER}", &size);',
        f'\tif (mark && size == sizeof("{VALUE}") && !memcmp(mark, "{VALUE}", size) && model &&',
        '\t    ((virt && !strcmp(model, "linux,dummy-virt")) ||',
        '\t     (of_flat_dt_is_compatible(root, "xiaomi,elish") && !strcmp(model, "Xiaomi Mi Pad 5 Pro (CSOT)") &&',
        '\t      elish04_storage_disabled("/soc@0/ufshc@1d84000") &&',
        '\t      elish04_storage_disabled("/soc@0/mmc@8804000")))) {',
        '\t\tpr_notice("ELISH04-CABLE accepted diagnostic device tree\\n");',
        '\t\treturn;', '\t}',
        '\tif (virt)', '\t\tearly_init_dt_scan_chosen_stdout();',
        '\tpr_emerg("ELISH04-CABLE STOP rejected device tree before device probing\\n");',
        '\twhile (true) cpu_relax();', '}', '',
    ])
    at = '\tsetup_machine_fdt(__fdt_pointer);\n'
    b.require(body.count(anchor) == 1 and body.count(at) == 1 and 'elish04_check_fdt' not in body, 'unexpected setup.c')
    include = '#include <linux/of_fdt.h>\n'
    b.require(body.count(include) == 1, 'unexpected includes')
    file.write_text(body.replace(include,include+'#include <linux/libfdt.h>\n').replace(anchor, check + anchor).replace(at, at+'\telish04_check_fdt();\n'))


def initramfs(work):
    supervisor = work/'stage0-init'
    b.run(['aarch64-linux-gnu-gcc', '-O2', '-static', '-march=armv8.2-a+norcpc', '-Werror', '-Wall', '-Wextra',
           '-fstack-protector-strong', '-D_FORTIFY_SOURCE=2', '-Wl,-z,relro,-z,now', '-s',
           b.TOOLS/'elish04_cable_stage0.c', '-o', supervisor], log=work/'compile-init.log')
    b.require(b.elf_deps(supervisor) == [], 'stage0 init must be static')
    index = json.loads(PAYLOAD.read_text())['files']
    directories = {'dev', 'proc', 'sys'} | {str(sub) for item in FIRMWARE for sub in Path(item).parents if sub != Path('.')}
    data = bytearray()
    for i, name in enumerate(sorted(directories), 1):
        data += record(i, name, 0o40755)
    i = len(directories)+1
    for name, major, minor in [('dev/console', 5, 1), ('dev/kmsg', 1, 11)]:
        data += record(i, name, 0o20600, rdev=(major, minor)); i += 1
    data += record(i, 'init', 0o100755, supervisor.read_bytes()); i += 1
    for item in FIRMWARE:
        source = SCRATCH/item
        b.pin(source, index[item]['sha256'])
        data += record(i, item, 0o100644, source.read_bytes()); i += 1
    data += record(0, 'TRAILER!!!', 0)
    out = work/'stage0.cpio.gz'
    out.write_bytes(gzip.compress(data, compresslevel=6, mtime=0))
    return out


def dt_offset(kernel):
    b.require(len(kernel) >= 64 and kernel[56:60] == b'ARMd', 'invalid ARM64 Image')
    effective = struct.unpack_from('<Q', kernel, 16)[0]
    b.require(len(kernel) <= effective < 96*2**20, 'invalid ARM64 effective image size')
    return (effective + 4095) & -4096


def recovery_ramoops(dtb):
    b.require(b.run(['fdtget','-tx',dtb,RAMOOPS,'reg']).split() == ['0','b0000000','0','400000'], 'ramoops region differs')
    b.require('no-map' in b.run(['fdtget','-p',dtb,RAMOOPS]).split(), 'ramoops reservation is not no-map')
    for name, value in RECOVERY_LAYOUT.items():
        b.run(['fdtput','-tx',dtb,RAMOOPS,name,f'{value:x}'])
        b.require(int(b.run(['fdtget','-tx',dtb,RAMOOPS,name]).strip(),16) == value, name)


def pack(out, image, dtb):
    page = 4096
    kernel = image.read_bytes()
    tree = dtb.read_bytes()
    offset = dt_offset(kernel)
    b.require(len(tree) >= 40 and tree[:4] == bytes.fromhex('d00dfeed') and struct.unpack_from('>I',tree,4)[0] == len(tree), 'invalid DTB')
    ramdisk = gzip.compress(record(0, 'TRAILER!!!', 0), compresslevel=6, mtime=0)
    header = struct.pack('<8s9I1536s', b'ANDROID!', offset+len(tree), len(ramdisk), 0, 1580, 0, 0, 0, 0, 3, CMDLINE.encode())
    align = lambda data: data + bytes(-len(data) % page)
    f = out/'elish04-csot-stage0-TEMP-ONLY.img'
    with f.open('xb') as stream:
        for data in (header, kernel+bytes(offset-len(kernel))+tree, ramdisk): stream.write(align(data))
    b.require(f.stat().st_size < 128*2**20, 'exceeds the size of the working recovery example')
    return f


def main():
    b.require(os.geteuid() != 0 and SOURCE.resolve(strict=True) == SOURCE and BASE.resolve(strict=True) == BASE, 'unexpected workspace')
    for f, sha in [(b.KERNEL, b.KERNEL_HASH), (BOARD, BOARD_SHA), (SOURCE/'.config', CONFIG_SHA), (PAYLOAD, PAYLOAD_SHA)]: b.pin(f, sha)
    b.require(NATIVE.resolve(strict=True) == NATIVE and
              b.run(['findmnt', '-n', '-o', 'UUID,FSTYPE', '-T', NATIVE]).strip() == NATIVE_UUID+' ext4', 'incorrect native build volume')
    b.require(shutil.disk_usage(NATIVE).free >= 12*2**30 and shutil.disk_usage('/mnt/d').free >= 13*2**30 and
              shutil.disk_usage('/mnt/e').free >= 2*2**30, 'insufficient host disk reserve')
    env = {**os.environ, 'LC_ALL': 'C'}
    for name in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'): env.pop(name, None)
    work = Path(tempfile.mkdtemp(prefix='kernel-cable-stage0.', dir=NATIVE))
    out = Path(tempfile.mkdtemp(prefix='fastboot-stage0-', dir=BASE))
    print('WORK',work,'REPORT',out,flush=True)
    source = safe_tree(work)
    b.require(shutil.disk_usage('/mnt/d').free >= 6*2**30, 'host disk reserve after copying')
    ramdisk = initramfs(work)
    gate(source)
    (out/'setup-cable.patch').write_bytes(subprocess.check_output(['git','-C',source,'diff','--binary','HEAD','--','arch/arm64/kernel/setup.c'], timeout=45))
    print('Pinned kernel copy and stage-0 ramdisk prepared',flush=True)
    b.run([source/'scripts/config', '--file', source/'.config', '--set-str', 'CMDLINE', CMDLINE,
           '--enable', 'CMDLINE_FORCE', '--enable', 'INITRAMFS_FORCE', '--set-str', 'INITRAMFS_SOURCE', str(ramdisk),
           *[arg for name in BLOCK_OFF for arg in ('--disable', name)]], cwd=source)
    b.run([*BUILD, 'olddefconfig'], cwd=source, env=env, log=work/'configure.log')
    before = cfg(embedded(b.KERNEL)); after = cfg((source/'.config').read_text())
    for name in before.keys() | after.keys():
        if name.startswith(('SECURITY', 'MODULE_SIG', 'ARM64_PTR_AUTH', 'ARM64_BTI', 'SECCOMP', 'IMA', 'LOCK_DOWN', 'SYSTEM_TRUSTED')):
            b.require(before.get(name,'n') == after.get(name,'n'), f'security configuration drift: {name}')
    required = {'CMDLINE_FORCE':'y','INITRAMFS_FORCE':'y','CMDLINE':json.dumps(CMDLINE),'INITRAMFS_SOURCE':json.dumps(str(ramdisk)), 'PSTORE_CONSOLE':'y'}
    b.require(all(after.get(k) == v for k,v in required.items()) and
              all(after.get(k,'n') == 'n' for k in (*BLOCK_OFF,'BOOT_CONFIG','BLK_DEV_RAM')), 'guard configuration')
    (out/'config-diff.json').write_text(json.dumps({k:[before.get(k,'n'),after.get(k,'n')] for k in sorted(before.keys() | after.keys())
                         if before.get(k,'n') != after.get(k,'n')},indent=2)+'\n')
    print('Building Image in the isolated native ext4 kernel work tree',flush=True)
    with (work/'build.log').open('w') as log:
        subprocess.run([*BUILD, '-j4', 'Image'], cwd=source, env=env, stdin=subprocess.DEVNULL, stdout=log,
                       stderr=subprocess.STDOUT, check=True, timeout=7200)
    image = out/'Image-stage0'
    shutil.copyfile(source/'arch/arm64/boot/Image', image)
    build_log = (work/'build.log').read_text(errors='replace')
    b.require(re.search(r'^\s*CC\s+arch/arm64/kernel/setup\.o\s*$',build_log,re.M) and
              re.search(r'^\s*AS\s+usr/initramfs_data\.o\s*$',build_log,re.M), 'missing regeneration of setup or embedded archive')
    b.require(cfg(embedded(image)) == after, 'compiled config differs')
    b.require((source/'usr/initramfs_inc_data').read_bytes() == ramdisk.read_bytes() and
              image.read_bytes().count(ramdisk.read_bytes()) == 1, 'built-in archive mismatch')
    dtb = out/'elish-csot-stage0.dtb'
    shutil.copyfile(BOARD, dtb)
    for node in ('/soc@0/ufshc@1d84000', '/soc@0/mmc@8804000'):
        b.run(['fdtput','-t','s',dtb,node,'status','disabled'])
        b.require(b.run(['fdtget',dtb,node,'status']).strip() == 'disabled', node)
    b.run(['fdtput','-t','s',dtb,'/',MARKER,VALUE])
    recovery_ramoops(dtb)
    f = pack(out,image,dtb)
    for name in ('build.log','configure.log','compile-init.log'):
        shutil.copyfile(work/name,out/name)
    b.pin(SOURCE/'.config', CONFIG_SHA); b.pin(b.KERNEL, b.KERNEL_HASH); b.pin(BOARD, BOARD_SHA)
    (out/'manifest.json').write_text(json.dumps({'scope':'offline CSOT Fastboot temporary stage-0 kernel/DTB probe',
        'real_device_tested':False,'authorized_to_flash':False,'build_root':str(work),'kernel_git':GIT,'config_sha256':b.sha(source/'.config'),
        'build_type':'incremental isolated native ext4; setup, initramfs and final Image regenerated',
        'embedded_initramfs_sha256':b.sha(ramdisk),'forced_cmdline':CMDLINE,'storage_drivers_disabled_in_config':list(BLOCK_OFF),
        'recovery_ramoops_layout':RECOVERY_LAYOUT,
        'dtb_offset_from_image_start':dt_offset(image.read_bytes()),
        'outputs':{x.name:{'bytes':x.stat().st_size,'sha256':b.sha(x)} for x in (image,dtb,f)}},indent=2)+'\n')
    print('BUILT',f,flush=True)


if __name__ == '__main__':
    main()
