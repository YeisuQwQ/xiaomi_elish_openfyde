from pathlib import Path
import subprocess as s, sys

# Earlier `elish04-ufs-ramos-boot-TEMP-ONLY.img` FAILED to bring up USB RNDIS!
# Why? Because when we rebuilt kernel with UFS enabled, `pack_ufs_ramos_boot.py` passed `--ramdisk mesa.cpio.gz` to mkbootimg, whereas the ORIGINAL ramos kernel had mesa.cpio.gz EMBEDDED inside Image AND also appended at boot header, and original cmdline had `init=/elish04-no-disk-root`?
# Let's inspect working `elish04-ramos-noreboot-TEMP-ONLY.img` header & cmdline & embedded initramfs!

d = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
work = d/'elish04-ramos-noreboot-TEMP-ONLY.img'
sys.path.insert(0, '/mnt/e/AI2/tmp')
from elish04_cable_verify import boot_parts
fields, kdt, rd2 = boot_parts(work.read_bytes())
print('Working image cmdline:', fields['cmdline'])
print('kernel size:', len(kdt), 'ramdisk size:', len(rd2))

# Compare UFS RAMOS image header:
u = d/'elish04-ufs-ramos-boot-TEMP-ONLY.img'
uf, uk, ur = boot_parts(u.read_bytes())
print('UFS RAMOS cmdline:', uf['cmdline'])
print('UFS kernel size:', len(uk), 'ramdisk size:', len(ur))

# Notice: original kernel has `CONFIG_CMDLINE_FORCE` or `CONFIG_INITRAMFS_FORCE`! Check .config!
cfg = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src/.config').read_text()
for l in cfg.splitlines():
    if 'CMDLINE' in l or 'INITRAMFS' in l:
        print('CFG:', l)
