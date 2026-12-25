from pathlib import Path
import subprocess as s, os, re

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

# Set panel driver & touchscreen built-in =y so display and touch work immediately without initramfs/modules!
scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
for sym in [
    'DRM_PANEL_NOVATEK_NT36523',
    'TOUCHSCREEN_NT36523_SPI',
    'ATH11K',
    'ATH11K_PCI',
    'POWER_SEQUENCING_QCOM_WCN',
    'SCSI_UFSHCD', 'SCSI_UFSHCD_PLATFORM', 'SCSI_UFS_QCOM', 'PHY_QCOM_QMP_UFS',
    'DRM_MSM', 'DRM_MSM_DSI', 'DRM_MSM_DSI_7NM_PHY',
]:
    s.run(scfg + ['--enable', sym], cwd=SRC, env=env, check=True)
# Also check POWER_SEQUENCING_QCOM_WCN=y already yes

# Find panel orientation property assignment in drm_connector.c
dc = SRC/'drivers/gpu/drm/drm_connector.c'
dct = dc.read_text()
# Search for panel_orientation property set: `drm_object_property` or `panel_orientation`
for m in re.finditer(r'panel_orientation', dct):
    print('panel_orientation @', m.start(), ':', dct[max(0,m.start()-80):m.end()+180].replace('\n', ' | '))
# Find `drm_mode_panel_orientation` or `config->panel_orientation_property`
i = dct.find('panel_orientation_property')
while i >= 0:
    print('prop ctx:', dct[max(0,i-200):i+250])
    i = dct.find('panel_orientation_property', i+200)
    break

# Patch the static panel orientation set function (in 7.3.8 often named `drm_connector_set_panel_orientation_with_quirk` or property init `drm_connector_attach_panel_orientation_property`)
# Simplest robust override: in `drm_connector_init` after panel orientation property set, OR find `set_panel_orientation` function:
m2 = re.search(r'int\s+drm_connector_set_panel_orientation\w*\s*\([^)]*\)\s*\{', dct)
if m2:
    end = dct.find('\n}', m2.end())
    body = dct[m2.end():end]
    print('FOUND set_panel_orientation func:', body[:500])
    # Replace `panel_orientation` argument value with DRM_MODE_PANEL_ORIENTATION_NORMAL
    new_body = re.sub(r'\bpanel_orientation\b(?!\s*=)', 'DRM_MODE_PANEL_ORIENTATION_NORMAL', body, count=1) if 'panel_orientation' in body else body
    # Even simpler: force the orientation variable value in body
    lines = body.splitlines()
    for li, l in enumerate(lines):
        if '=' in l and 'orientation' in l:
            lines[li] = re.sub(r'=\s*[^;]+;', '= DRM_MODE_PANEL_ORIENTATION_NORMAL;', l)
    new_body = '\n'.join(lines)
    dct = dct[:m2.end()] + new_body + dct[end:]
    dc.write_text(dct)
    print('Patched panel orientation lines')

s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)
cfg_f = (SRC/'.config').read_text()
for kw in ['CONFIG_DRM_PANEL_NOVATEK_NT36523=', 'CONFIG_TOUCHSCREEN_NT36523_SPI=', 'CONFIG_ATH11K=', 'CONFIG_ATH11K_PCI=', 'CONFIG_SCSI_UFSHCD=', 'CONFIG_POWER_SEQUENCING_QCOM_WCN=']:
    for l in cfg_f.splitlines():
        if kw in l and l.startswith('CONFIG_'):
            print('OK:', l)

with Path('/home/yeisu/k738-build2.log').open('w') as lg:
    r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8',
               'Image', 'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-csot.dtb'], cwd=SRC, env=env, stdin=s.DEVNULL, stdout=lg, stderr=s.STDOUT, timeout=3600)
print('BUILD RC =', r.returncode)
if r.returncode != 0:
    lines = Path('/home/yeisu/k738-build2.log').read_text().splitlines()
    errs = [l for l in lines if 'error:' in l or 'Error' in l]
    print('Errors:\n' + '\n'.join(errs[:20]))
    print('Tail:\n' + '\n'.join(lines[-25:]))
    raise SystemExit(1)
print('Image & CSOT DTB built successfully!')
