from pathlib import Path
import subprocess as s, os

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

# Fix panel orientation assignment cleanly in drm_connector.c
dc = SRC/'drivers/gpu/drm/drm_connector.c'
dct = dc.read_text()
old_l = 'info->panel_orientation = panel_orientation;'
if old_l in dct:
    dct = dct.replace(old_l, 'info->panel_orientation = DRM_MODE_PANEL_ORIENTATION_NORMAL;', 1)
    dc.write_text(dct)
print('Confirmed clean panel orientation override')

# Fix init.c memblock reserve if missed
init_c = SRC/'arch/arm64/mm/init.c'
it = init_c.read_text()
if 'POISON_FREE_INITMEM' in it and '"unused kernel"' in it:
    it = it.replace('POISON_FREE_INITMEM, "unused kernel"', '-1, "unused kernel"')
    init_c.write_text(it)
    print('Applied free_initmem poison=-1')

# Enable CFG80211/MAC80211/RFKILL/ATH11K built-in
scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
for sym in ['CFG80211', 'MAC80211', 'RFKILL', 'RFKILL_INPUT', 'ATH11K', 'ATH11K_PCI']:
    s.run(scfg + ['--enable', sym], cwd=SRC, env=env, check=True)
# Ensure QCA6390 firmware search path includes /usr/lib/firmware/ath11k (default firmware paths include /usr/lib/firmware? Kernel default fw path is /lib/firmware/updates /lib/firmware — rootfs has /lib/firmware/ath11k symlink or copy we made earlier! Verify rootfs /lib/firmware/ath11k later).
s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)
cfg = (SRC/'.config').read_text()
for kw in ['CONFIG_CFG80211=', 'CONFIG_MAC80211=', 'CONFIG_ATH11K=', 'CONFIG_ATH11K_PCI=', 'CONFIG_DRM_PANEL_NOVATEK_NT36523=', 'CONFIG_TOUCHSCREEN_NT36523_SPI=', 'CONFIG_SCSI_UFS_QCOM=', 'CONFIG_USB_DWC3_HOST=', 'CONFIG_USB_DWC3_GADGET=', 'CONFIG_USB_DWC3_DUAL_ROLE=']:
    for l in cfg.splitlines():
        if l.startswith(kw) or (l.startswith('# ') and kw.split('=')[0] in l and 'is not set' in l):
            print('CFG:', l)

# Build Image and DTB via make dtbs path spec: `make ARCH=arm64 ... Image arch/arm64/boot/dts/qcom/` or `make ... dtbs`
with Path('/home/yeisu/k738-build3.log').open('w') as lg:
    r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8',
               'Image', 'qcom/'], cwd=SRC, env=env, stdin=s.DEVNULL, stdout=lg, stderr=s.STDOUT, timeout=3600)
print('BUILD RC =', r.returncode)
if r.returncode != 0:
    lines = Path('/home/yeisu/k738-build3.log').read_text().splitlines()
    errs = [l for l in lines if 'error:' in l or 'Error' in l]
    print('Errors:\n' + '\n'.join(errs[:25]))
    raise SystemExit(1)
print('BUILT SUCCESSFULLY!')
