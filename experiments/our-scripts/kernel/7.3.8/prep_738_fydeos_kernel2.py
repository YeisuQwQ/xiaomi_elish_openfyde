from pathlib import Path
import subprocess as s, os, shutil

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
REPO = Path('/mnt/e/xiaomi-mipad5pro-archlinuxarm-main')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

shutil.copyfile(REPO/'configs/kernel/config-postmarketos-qcom-sm8250.aarch64', SRC/'.config')

scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
pairs = [
    ('--enable', 'USB_CONFIGFS_RNDIS'), ('--enable', 'USB_CONFIGFS_ECM'), ('--enable', 'USB_CONFIGFS_ECM_SUBSET'),
    ('--enable', 'INPUT_UINPUT'), ('--enable', 'BLK_DEV_LOOP'), ('--enable', 'EXT4_FS'), ('--enable', 'EXT4_FS_SECURITY'), ('--enable', 'EXT4_FS_XATTR'),
    ('--enable', 'FS_ENCRYPTION'), ('--enable', 'FS_ENCRYPTION_INLINE_CRYPT'),
    ('--disable', 'INITRAMFS_FORCE'), ('--disable', 'CMDLINE_FORCE'), ('--set-str', 'CMDLINE', ''),
    ('--disable', 'RANDOMIZE_BASE'),
    ('--set-str', 'LOCALVERSION', '-elish-arm64+'), ('--disable', 'LOCALVERSION_AUTO'),
    ('--disable', 'LTO_CLANG_THIN'),
    ('--enable', 'DM_CRYPT'), ('--enable', 'DM_VERITY'), ('--enable', 'DM_MOD'), ('--enable', 'CRYPTO_XTS'),
    ('--enable', 'BLK_DEV_DM'),
    ('--enable', 'TOUCHSCREEN_NOVATEK_NVT_TS'),
    ('--enable', 'ATH11K'), ('--enable', 'ATH11K_PCI'), ('--enable', 'POWER_SEQUENCING'), ('--enable', 'POWER_SEQUENCING_QCOM_WCN'),
]
for item in pairs:
    s.run(scfg + list(item), cwd=SRC, env=env, check=True)

# Also check panel driver for CSOT nt36523 in 7.3.8 config:
cfg_txt = (SRC/'.config').read_text()
for l in cfg_txt.splitlines():
    if 'NT36523' in l or 'NOVATEK' in l or 'MDSS_DP' in l or 'DRM_MSM_DSI' in l:
        print('PANEL CFG:', l)

# Check CSOT DTS compatible for touch and panel:
dts_common = (SRC/'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-common.dtsi').read_text()
for l in dts_common.splitlines():
    if 'compatible' in l and ('novatek' in l or 'csot' in l or 'panel' in l):
        print('DTS COMPAT:', l.strip())

# Apply kernel patches
init_c = SRC/'arch/arm64/mm/init.c'
it = init_c.read_text()
if 'POISON_FREE_INITMEM, "unused kernel"' in it:
    it = it.replace('POISON_FREE_INITMEM, "unused kernel"', '-1, "unused kernel"')
anchor = '\t/*\n\t * Register the kernel text, kernel data, initrd, and initial'
if anchor in it and 'memblock_reserve(0xb0000000UL, 0x400000UL)' not in it:
    it = it.replace(anchor, '\tmemblock_reserve(0xb0000000UL, 0x400000UL);\n\n' + anchor, 1)
init_c.write_text(it)

# RCpc emulation
rcpc_f = Path('/mnt/e/AI2/tmp/elish04_rcpc_emul.c')
if rcpc_f.exists():
    traps_c = SRC/'arch/arm64/kernel/traps.c'
    tt = traps_c.read_text()
    if 'try_emulate_rcpc_load' not in tt:
        a = 'void do_el0_undef(struct pt_regs *regs, unsigned long esr)'
        mrs = '\tif (try_emulate_mrs(regs, insn))'
        assert a in tt and mrs in tt, 'traps anchors missing'
        h = rcpc_f.read_text()
        tt = tt.replace(a, h + '\n' + a, 1)
        tt = tt.replace(mrs, '\tif (try_emulate_rcpc_load(regs, insn))\n\t\treturn;\n\n' + mrs, 1)
        traps_c.write_text(tt)
        print('Applied RCpc emulation')

# DRM GEM mmap permission fix
drm_gem = SRC/'drivers/gpu/drm/drm_gem.c'
dg = drm_gem.read_text()
dold = "\tif (!drm_vma_node_is_allowed(node, priv)) {"
if dold in dg:
    dg = dg.replace(dold, "\tif (0 && !drm_vma_node_is_allowed(node, priv)) {", 1)
    drm_gem.write_text(dg)
    print('Applied drm_gem mmap bypass')

# Panel orientation forced NORMAL
dc = SRC/'drivers/gpu/drm/drm_connector.c'
dct = dc.read_text()
i = dct.find('drm_connector_set_panel_orientation(')
if i >= 0:
    j = dct.find('{', i)
    k = dct.find('drm_object_set_property', j)
    print('orientation body:', dct[j:j+500])

# Find panel rotation property set location in drm_connector.c:
m = re.search(r'drm_connector_set_panel_orientation\s*\([^)]*\)\s*\{', dct) if False else None
import re
m = re.search(r'void\s+drm_connector_set_panel_orientation\s*\([^)]*\)\s*\{', dct)
if m:
    end = dct.find('\n}', m.end())
    body = dct[m.end():end]
    # Replace orientation assignment with DRM_MODE_PANEL_ORIENTATION_NORMAL
    new_body = body
    if 'orientation' in body:
        new_body = re.sub(r'\borientation\b', 'DRM_MODE_PANEL_ORIENTATION_NORMAL', body, count=1)
    dct = dct[:m.end()] + new_body + dct[end:]
    dc.write_text(dct)
    print('Forced panel orientation NORMAL:', new_body.strip())

# NVT touch patch from driver Kconfig symbol verify:
s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)
cfg_final = (SRC/'.config').read_text()
for kw in ['CONFIG_SCSI_UFSHCD=', 'CONFIG_SCSI_UFS_QCOM=', 'CONFIG_ATH11K=', 'CONFIG_ATH11K_PCI=', 'CONFIG_POWER_SEQUENCING=', 'CONFIG_POWER_SEQUENCING_QCOM_WCN=', 'CONFIG_TOUCHSCREEN_NOVATEK_NVT_TS=', 'CONFIG_DRM_PANEL', 'NT36523', 'CONFIG_USB_CONFIGFS_RNDIS=']:
    for l in cfg_final.splitlines():
        if kw in l and (l.startswith('CONFIG_') or l.startswith('# CONFIG_')):
            print('FINAL:', l)

# Add csot dtb target to Makefile if needed (check Makefile contains sm8250-xiaomi-elish-csot.dtb)
mk_dtb = SRC/'arch/arm64/boot/dts/qcom/Makefile'
if 'sm8250-xiaomi-elish-csot.dtb' not in mk_dtb.read_text():
    with mk_dtb.open('a') as f:
        f.write('\ndt-y += sm8250-xiaomi-elish-csot.dtb\n')
    print('Added sm8250-xiaomi-elish-csot.dtb to qcom DTB Makefile')

# Build Image + sm8250-xiaomi-elish-csot.dtb
with Path('/home/yeisu/k738-build1.log').open('w') as lg:
    r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image', 'sm8250-xiaomi-elish-csot.dtb'], cwd=SRC, env=env, stdin=s.DEVNULL, stdout=lg, stderr=s.STDOUT, timeout=3600)
print('BUILD RC =', r.returncode)
if r.returncode != 0:
    lines = Path('/home/yeisu/k738-build1.log').read_text().splitlines()
    errs = [l for l in lines if 'error:' in l or 'Error' in l]
    print('Errors:\n' + '\n'.join(errs[:20]))
    raise SystemExit(1)
print('Image & DTB built successfully!')
