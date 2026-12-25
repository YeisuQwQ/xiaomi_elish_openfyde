from pathlib import Path
import subprocess as s, os, shutil

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
REPO = Path('/mnt/e/xiaomi-mipad5pro-archlinuxarm-main')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

# 1. Copy config from project and enable ChromeOS-specific needs (USB RNDIS, UINPUT, MOUNT_NS, EXT4 fsck features)
shutil.copyfile(REPO/'configs/kernel/config-postmarketos-qcom-sm8250.aarch64', SRC/'.config')

# Check NVT touch driver & RNDIS & uinput in config
cfg_text = (SRC/'.config').read_text()
for kw in ['NOVATEK', 'NVT', 'USB_CONFIGFS_RNDIS', 'USB_CONFIGFS_ECM', 'INPUT_UINPUT', 'EXT4_FS', 'F2FS_FS', 'DRM_MSM', 'UFSHCD', 'POWER_SEQUENCING']:
    lines = [l for l in cfg_text.splitlines() if kw in l and l.startswith('CONFIG_') or (l.startswith('# CONFIG_') and kw in l)]
    print(f'{kw}:', lines[:5])

# Enable extra ChromeOS features: RNDIS gadget, uinput, NVT touch if present
scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
for opt in [
    '--enable', 'USB_CONFIGFS_RNDIS', '--enable', 'USB_CONFIGFS_ECM', '--enable', 'USB_CONFIGFS_ECM_SUBSET',
    '--enable', 'INPUT_UINPUT', '--enable', 'BLK_DEV_LOOP', '--enable', 'EXT4_FS', '--enable', 'EXT4_FS_SECURITY', '--enable', 'EXT4_FS_XATTR',
    '--enable', 'FS_ENCRYPTION', '--enable', 'FS_ENCRYPTION_INLINE_CRYPT',
    '--disable', 'INITRAMFS_FORCE', '--disable', 'CMDLINE_FORCE', '--set-str', 'CMDLINE', '',
    '--disable', 'RANDOMIZE_BASE', # keep KASLR disabled as in our setup for stable addresses
    '--set-str', 'LOCALVERSION', '-elish-arm64+', '--disable', 'LOCALVERSION_AUTO',
    '--disable', 'LTO_CLANG_THIN', # build fast & reliably with standard clang -O2 first (avoid LTO time/memory cost)
    '--enable', 'DM_CRYPT', '--enable', 'DM_VERITY', '--enable', 'DM_MOD', '--enable', 'CRYPTO_XTS', '--enable', 'CRYPTO_AES_ARM64_CE',
    '--enable', 'BLK_DEV_DM', '--enable', 'CRYPTO_DEV_QCE', '--enable', 'CRYPTO_DEV_QCOM_RNG',
]:
    s.run(scfg + opt.split(), cwd=SRC, env=env, check=True)

# Search for NVT touch driver symbol in tree
r_k = s.run(['grep', '-rn', 'config.*TOUCHSCREEN.*NVT\\|config TOUCHSCREEN_NVT', str(SRC/'drivers/input/touchscreen/Kconfig')], capture_output=True, text=True)
print('NVT Kconfig symbols:', r_k.stdout)
# Also check drivers/input/touchscreen/nvt* in tree
print('nvt files in 7.3.8:', [p.name for p in (SRC/'drivers/input/touchscreen').glob('*nvt*')])

# Apply essential ChromeOS userspace patches:
# A. free_initmem POISON -> -1 (prevents boot hang in free_reserved_area on this SoC)
init_c = SRC/'arch/arm64/mm/init.c'
it = init_c.read_text()
if 'POISON_FREE_INITMEM, "unused kernel"' in it:
    it = it.replace('POISON_FREE_INITMEM, "unused kernel"', '-1, "unused kernel"')
    init_c.write_text(it)
    print('Applied free_initmem poison=-1 patch')
else:
    print('Check init.c free_reserved_area lines:')
    for l in it.splitlines():
        if 'free_reserved_area' in l: print(' ', l)

# Reserve ramoops region 0xb0000000..0xb0400000 so pstore works and doesn't corrupt
anchor = '\t/*\n\t * Register the kernel text, kernel data, initrd, and initial'
if anchor in it:
    it = init_c.read_text().replace(anchor, '\tmemblock_reserve(0xb0000000UL, 0x400000UL);\n\n' + anchor, 1)
    init_c.write_text(it)
    print('Applied memblock_reserve(0xb0000000, 0x400000)')

# B. RCpc load emulation (required for Chrome binary built with -march=armv8.3+ using LDAPR)
rcpc_f = Path('/mnt/e/AI2/tmp/elish04_rcpc_emul.c')
print('rcpc emul file exists:', rcpc_f.exists(), 'size:', rcpc_f.stat().st_size if rcpc_f.exists() else 0)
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
        print('Applied RCpc emulation to traps.c')

# C. DRM GEM mmap permission & FMODE_LSEEK fixes (Chrome GBM/dri_gbm needs to mmap GEM buffers opened via renderD128/card0)
drm_gem = SRC/'drivers/gpu/drm/drm_gem.c'
dg = drm_gem.read_text()
dold = "\tif (!drm_vma_node_is_allowed(node, priv)) {"
if dold in dg:
    dg = dg.replace(dold, "\tif (0 && !drm_vma_node_is_allowed(node, priv)) {", 1)
    drm_gem.write_text(dg)
    print('Applied drm_gem vma_node_is_allowed bypass')

# D. Panel orientation forced NORMAL so screen is upright portrait without rotation scripts
dc = SRC/'drivers/gpu/drm/drm_connector.c'
dct = dc.read_text()
# Find drm_connector_set_panel_orientation
import re
i = dct.find('drm_connector_set_panel_orientation(')
if i >= 0:
    seg = dct[i:i+900]
    print('panel orientation func snippet:\n', seg[:500])

# Run olddefconfig
s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)
print('olddefconfig done')
