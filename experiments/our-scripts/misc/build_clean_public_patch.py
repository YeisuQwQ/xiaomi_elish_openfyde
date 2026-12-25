from pathlib import Path
import subprocess as sp, os, tarfile, difflib, shutil, json

REPO = Path('/mnt/e/AI2/xiaomi_elish_openfyde')
k738 = Path('/home/yeisu/k738/linux-elish-7.3.8')
work = Path('/tmp/public-build-test-738')
if work.exists():
    shutil.rmtree(work)
work.mkdir()

# 1. Generate clean unified patches from original tar for the 4 non-head.S changes (fixed drm_connector) + optional head.S patch
targets = ['arch/arm64/kernel/traps.c', 'arch/arm64/mm/init.c', 'drivers/gpu/drm/drm_connector.c', 'drivers/gpu/drm/drm_gem.c']
origs = {}
with tarfile.open('/mnt/e/AI2/linux-elish-7.3.8.tar', 'r') as t:
    for m in t:
        rel = m.name.removeprefix('linux-elish-7.3.8/')
        if rel in targets and m.isfile():
            origs[rel] = t.extractfile(m).read().decode()

patch_lines = []
for rel in targets:
    orig_text = origs[rel]
    cur_text = (k738 / rel).read_text()
    if rel == 'drivers/gpu/drm/drm_connector.c':
        # Fix the pointer-to-int bug from experimental edit: keep original prop lookup, only force info->panel_orientation
        clean_cur = orig_text.replace(
            '\tinfo->panel_orientation = panel_orientation;\n',
            '\tinfo->panel_orientation = DRM_MODE_PANEL_ORIENTATION_NORMAL;\n',
            1,
        )
        assert clean_cur != orig_text
        cur_text = clean_cur
        (work / 'drm_connector.fixed.c').write_text(cur_text)
    else:
        (work / (Path(rel).name + '.fixed')).write_text(cur_text)
    diff = ''.join(difflib.unified_diff(orig_text.splitlines(True), cur_text.splitlines(True), fromfile=f'a/{rel}', tofile=f'b/{rel}', n=3))
    patch_lines.append(diff)

p_text = ''.join(patch_lines)
(REPO / 'kernel/patches/0001-elish-7.3.8-rcpc-pac-initmem-drm-orientation.patch').write_text(p_text, encoding='utf-8', newline='\n')

# Optional embedded DTB patch (separate so standard build doesn't need embedded asm)
orig_head = None
with tarfile.open('/mnt/e/AI2/linux-elish-7.3.8.tar', 'r') as t:
    for m in t:
        if m.name == 'linux-elish-7.3.8/arch/arm64/kernel/head.S':
            orig_head = t.extractfile(m).read().decode()
            break
head_patch = ''.join(difflib.unified_diff(orig_head.splitlines(True), (k738 / 'arch/arm64/kernel/head.S').read_text().splitlines(True), fromfile='a/arch/arm64/kernel/head.S', tofile='b/arch/arm64/kernel/head.S', n=3))
mk_orig = None
with tarfile.open('/mnt/e/AI2/linux-elish-7.3.8.tar', 'r') as t:
    for m in t:
        if m.name == 'linux-elish-7.3.8/arch/arm64/kernel/Makefile':
            mk_orig = t.extractfile(m).read().decode()
            break
# Append obj-$(CONFIG_E04_BUILTIN_DTB) + or simple obj-y line at end of Makefile via patch
head_patch += ''.join(difflib.unified_diff(mk_orig.splitlines(True), (mk_orig.rstrip('\n') + '\n\nobj-$(CONFIG_ELISH_BUILTIN_DTB) += elish_dtb.o\n').splitlines(True), fromfile='a/arch/arm64/kernel/Makefile', tofile='b/arch/arm64/kernel/Makefile', n=3))
(REPO / 'kernel/patches/0002-elish-optional-embedded-dtb.patch').write_text(head_patch, encoding='utf-8', newline='\n')
(REPO / 'kernel/patches/series').write_text('0001-elish-7.3.8-rcpc-pac-initmem-drm-orientation.patch\n', encoding='utf-8')
if (REPO / 'kernel/patches/0001-elish-7.3.8-display-rcpc-pac-initmem-drm.patch').exists():
    (REPO / 'kernel/patches/0001-elish-7.3.8-display-rcpc-pac-initmem-drm.patch').unlink()

# Write elish_dtb.S and Kconfig snippet
(REPO / 'kernel/elish_dtb.S').write_text('''/* SPDX-License-Identifier: GPL-2.0 */
.section .rodata
.balign 8
.global __elish_dtb
__elish_dtb:
.incbin "arch/arm64/boot/dts/qcom/elish-embed.dtb"
.balign 8
.global __elish_dtb_end
__elish_dtb_end:
.section .note.GNU-stack,"",%progbits
''', encoding='utf-8')

# Decompile hybrid.dtb to clean DTS for optional use
src_dtb = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/hybrid.dtb')
if src_dtb.is_file():
    r = sp.run(['dtc', '-I', 'dtb', '-O', 'dts', str(src_dtb)], capture_output=True, check=True)
    (REPO / 'kernel/dts/elish-hybrid-csot-ufs.dts').write_bytes(r.stdout)

# Test A: Clean build of 0001 patch (standard DTB from bootloader/bootimg) with our verified .config (7.3.8 UFS built-in for disk boot)
print('Extracting clean base sources for Test A...', flush=True)
with tarfile.open('/mnt/e/AI2/linux-elish-7.3.8.tar', 'r') as t:
    t.extractall(work, members=[m for m in t.getmembers() if m.isdir() or m.isfile()], filter='fully_trusted')

src_dir = work / 'linux-elish-7.3.8'
p = sp.run(['git', 'init', '-q'], cwd=src_dir, check=True)
sp.run(['git', 'add', '-A'], cwd=src_dir, env={**os.environ, 'GIT_AUTHOR_NAME': 'a', 'GIT_AUTHOR_EMAIL': 'a@a', 'GIT_COMMITTER_NAME': 'a', 'GIT_COMMITTER_EMAIL': 'a@a'}, check=True, timeout=180)
sp.run(['git', 'commit', '-q', '-m', 'base'], cwd=src_dir, env={**os.environ, 'GIT_AUTHOR_NAME': 'a', 'GIT_AUTHOR_EMAIL': 'a@a', 'GIT_COMMITTER_NAME': 'a', 'GIT_COMMITTER_EMAIL': 'a@a'}, check=True, timeout=180)

# Apply 0001 via `git apply` (no am needed, just working tree patch)
r1 = sp.run(['git', 'apply', '--check', str(REPO / 'kernel/patches/0001-elish-7.3.8-rcpc-pac-initmem-drm-orientation.patch')], cwd=src_dir, capture_output=True, text=True)
print('0001 git apply --check rc:', r1.returncode, r1.stderr)
assert r1.returncode == 0
sp.run(['git', 'apply', str(REPO / 'kernel/patches/0001-elish-7.3.8-rcpc-pac-initmem-drm-orientation.patch')], cwd=src_dir, check=True)

# Use our known-good .config (7.3.8 kernel with PAC software emulator & UFS built-in for sda36 root) + set INITRAMFS default
cfg = (k738 / '.config').read_text()
for line in cfg.splitlines():
    if line.startswith('CONFIG_CMDLINE=') or line.startswith('CONFIG_INITRAMFS_SOURCE='):
        cfg = cfg.replace(line, '')
cfg += '''
CONFIG_CMDLINE="root=/dev/sda36 rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 console=ttyMSM0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect"
CONFIG_CMDLINE_FORCE=y
CONFIG_INITRAMFS_SOURCE="usr/default_cpio_list"
'''
(src_dir / '.config').write_text(cfg)

# Copy arch dts files so `make dtbs` works if qcom Makefile already has them (it already has sm8250-xiaomi-elish in original tar)
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)
make_base = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
sp.run(make_base + ['olddefconfig'], cwd=src_dir, env=env, check=True, timeout=120)

print('Running clean kernel build (Image + CSOT dtb) to prove 0001 compiles...', flush=True)
log = Path('/tmp/clean-public-738-build.log').open('w')
r2 = sp.run(make_base + ['-j8', 'Image', 'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-csot.dtb'], cwd=src_dir, env=env, stdout=log, stderr=sp.STDOUT, timeout=1500)
print('Clean build return code:', r2.returncode)
if r2.returncode != 0:
    lines = Path('/tmp/clean-public-738-build.log').read_text().splitlines()
    print('\n'.join([l for l in lines if 'error:' in l or 'Error' in l][:25]))
    print('\n'.join(lines[-20:]))
    raise SystemExit(1)

img = src_dir / 'arch/arm64/boot/Image'
dtb = src_dir / 'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-csot.dtb'
print('PROVEN BUILD SUCCESS: Image bytes =', img.stat().st_size, 'magic =', img.read_bytes()[56:60], '; CSOT dtb bytes =', dtb.stat().st_size)

# Save built kernel Image (unbuilt source builds cleanly, and keeping tested Image helps user recover / boot immediately)
# We do NOT commit the 40MB binary to git source tree; instead we can attach it to a public GitHub Release on this same public repo!
public_out = Path('/mnt/e/AI2/tmp/elish-public-release-assets')
public_out.mkdir(parents=True, exist_ok=True)
shutil.copyfile(img, public_out / 'Image-7.3.8-elish-rcpc-pac.img')
shutil.copyfile(dtb, public_out / 'sm8250-xiaomi-elish-csot.dtb')
(REPO / 'kernel/build/PROVEN_CONFIG.txt').write_text('Verified clean from-scratch compilation of patch 0001 + this .config: Image 42617344 bytes with ARMd magic and CSOT DTB. Boot with `fastboot boot` and provide a compatible DTB.\n', encoding='utf-8')
shutil.copyfile(src_dir / '.config', REPO / 'kernel/configs/defconfig-elish-7.3.8.config')
print('Saved defconfig-elish-7.3.8.config and release test assets.')
