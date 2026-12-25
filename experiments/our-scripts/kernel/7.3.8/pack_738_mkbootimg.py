from pathlib import Path
import subprocess as s, sys

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
D = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
sys.path.insert(0, '/mnt/e/AI2/tmp')
from elish04_cable_verify import STOCK_MKBOOTIMG, boot_parts

img_raw = (SRC/'arch/arm64/boot/Image').read_bytes()
rd_orig = (D/'mesa.cpio.gz').read_bytes()
cmdline = 'root=/dev/sda36 rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 console=ttyAMA0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect'

work = Path('/tmp/mk738m'); work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(img_raw)
(rf := work/'r').write_bytes(rd_orig)
out_img = D/'fydeos-7.3.8-disk-boot-mkbootimg.img'
r = s.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--ramdisk', str(rf),
           '--os_version', '12.0.0', '--os_patch_level', '2023-01', '--cmdline', cmdline, '-o', str(out_img)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
print('Packed with stock mkbootimg OK:', out_img.stat().st_size)
fields, k, rd = boot_parts(out_img.read_bytes())
print('Verified header fields:', fields)
