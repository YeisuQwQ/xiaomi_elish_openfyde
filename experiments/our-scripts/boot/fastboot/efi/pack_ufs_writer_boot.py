from pathlib import Path
import subprocess, gzip, struct, sys

wrd = Path('/tmp/wrd')
# Put the 3 UFS .ko modules inside /tmp/wrd/lib/modules/ and have init load them via syscall? Simpler: add a tiny sh binary? No, compile a tiny insmod in C using syscall(SYS_finit_module)!

loader_c = r'''#define _GNU_SOURCE
#include <fcntl.h>
#include <sys/syscall.h>
#include <stdio.h>
#include <unistd.h>
int main(void) {
    const char *mods[] = {"/lib/modules/ufshcd-core.ko", "/lib/modules/ufshcd-pltfrm.ko", "/lib/modules/ufs-qcom.ko"};
    for (int i = 0; i < 3; i++) {
        int fd = open(mods[i], O_RDONLY);
        if (fd >= 0) {
            syscall(SYS_finit_module, fd, "", 0);
            close(fd);
        }
    }
    sleep(4);
    return 0;
}
'''
Path('/tmp/modload.c').write_text(loader_c)
r = subprocess.run(['bash', '-c',
    'mkdir -p /tmp/wrd/lib/modules; cp /mnt/e/AI2/tmp/elish-r150-cable/ufs-modules/*.ko /tmp/wrd/lib/modules/; '
    '/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/sdk/extracted/toolchain/usr/bin/clang --target=aarch64-linux-gnu --sysroot=/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/sdk/extracted/sysroot -march=armv8.2-a+norcpc -static -O2 -w /tmp/modload.c -o /tmp/wrd/bin_modload'],
    capture_output=True, text=True)
print('modload compile rc', r.returncode, r.stderr[:300])
assert r.returncode == 0

# Prepend exec of /bin_modload at top of writer_init? Easier: rename init to real_init, make /init a C binary that runs modload first then execs real_init!
wrapper_c = r'''#include <unistd.h>
#include <sys/mount.h>
#include <sys/syscall.h>
#include <fcntl.h>
int main(void) {
    // Mount essential pseudo fs first so module loading works
    mount("proc", "/proc", "proc", 0, 0);
    mount("sysfs", "/sys", "sysfs", 0, 0);
    int fd = open("/lib/modules/ufshcd-core.ko", 0);
    if (fd >= 0) { syscall(273, fd, "", 0); close(fd); } // 273 = finit_module on arm64? check arm64 syscall number: finit_module is 273 on arm64!
    fd = open("/lib/modules/ufshcd-pltfrm.ko", 0);
    if (fd >= 0) { syscall(273, fd, "", 0); close(fd); }
    fd = open("/lib/modules/ufs-qcom.ko", 0);
    if (fd >= 0) { syscall(273, fd, "", 0); close(fd); }
    for (volatile int i = 0; i < 200000000; i++); // short delay ~2s
    execv("/real_init", (char*const[]){"real_init", 0});
    return 1;
}
'''
# Verify SYS_finit_module number on arm64: __NR_finit_module = 273 yes
Path('/tmp/wrap_init.c').write_text(wrapper_c)
subprocess.run(['mv', '/tmp/wrd/init', '/tmp/wrd/real_init'], check=True)
r = subprocess.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/tmp/wrap_init.c', '-o', '/tmp/wrd/init'], capture_output=True, text=True)
assert r.returncode == 0, r.stderr

# Pack new cpio.gz
out = bytearray()
ino = 1
for p in sorted(Path('/tmp/wrd').rglob('*')):
    if not p.is_file():
        if p.is_dir():
            rel = str(p.relative_to('/tmp/wrd')).encode() + b'\x00'
            hdr = ('070701' + f'{ino:08x}' + f'{0o40755:08x}' + '0'*16 + f'{len(rel):08x}' + '0'*8).encode()
            out.extend(hdr + rel)
            while len(out)%4: out.append(0)
            ino += 1
        continue
    rel = str(p.relative_to('/tmp/wrd')).encode() + b'\x00'
    data_b = p.read_bytes()
    hdr = ('070701' + f'{ino:08x}' + f'{0o100755:08x}' + f'{0:08x}' + f'{0:08x}' + f'{1:08x}' + f'{0:08x}' + f'{len(data_b):08x}' + f'{0:08x}'*4 + f'{len(rel):08x}' + f'{0:08x}').encode()
    out.extend(hdr + rel)
    while len(out)%4: out.append(0)
    out.extend(data_b)
    while len(out)%4: out.append(0)
    ino += 1
rel = b'TRAILER!!!\x00'
out.extend(('070701' + '0'*32 + f'{len(rel):08x}' + '0'*8).encode() + rel)
while len(out)%4: out.append(0)
out.extend(b'\x00' * 512)
gz = gzip.compress(bytes(out), compresslevel=6, mtime=0)
Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install/ufs-writer-initramfs.cpio.gz').write_bytes(gz)
print('final UFS writer initramfs gz size:', len(gz))

# Pack boot image with kernel Image (from build_mod_ufs_kernel kernel Image: UFS is module so boot won't block, embedded initramfs ignored because we pass external initramfs with rdinit=/init)
W = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
kernel = (W/'arch/arm64/boot/Image').read_bytes()

sys.path.insert(0, '/mnt/e/AI2/tmp')
from elish04_cable_verify import STOCK_MKBOOTIMG
work = Path('/tmp/mkwboot')
work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(kernel)
(rf := work/'r').write_bytes(gz)
out_img = Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install/ufs-writer-boot.img')
cmdline = 'root=/dev/ram0 rw rdinit=/init console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off clk_ignore_unused pd_ignore_unused'
ver, patch = 503318076 >> 11, 503318076 & 0x7ff
year, month = 2000 + ((patch >> 4) & 0x7f), patch & 0xf
r = subprocess.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--ramdisk', str(rf),
           '--os_version', f'{(ver>>14)&0x7f}.{(ver>>7)&0x7f}.{ver&0x7f}', '--os_patch_level', f'{year}-{month:02d}',
           '--cmdline', cmdline, '-o', str(out_img)], capture_output=True, text=True)
print('mkbootimg rc', r.returncode, out_img.stat().st_size if out_img.exists() else 0)
assert r.returncode == 0
