from pathlib import Path
import subprocess as sp, os, shutil

work = Path('/tmp/public-build-test-738')
src_dir = work / 'linux-elish-7.3.8'
k738 = Path('/home/yeisu/k738/linux-elish-7.3.8')
REPO = Path('/mnt/e/AI2/xiaomi_elish_openfyde')

# Save config then mrproper clean, reapply config cleanly (no duplicate symbols)
saved_cfg = (src_dir / '.config').read_text()
# Remove duplicate CMDLINE_FORCE lines and CMDLINE duplicates keeping last
clean_lines = []
seen = {}
for l in saved_cfg.splitlines():
    if l.startswith('CONFIG_CMDLINE_FORCE=') or l.startswith('CONFIG_CMDLINE=') or l.startswith('CONFIG_INITRAMFS_SOURCE='):
        seen[l.split('=')[0]] = l
    else:
        clean_lines.append(l)
clean_lines.extend(seen.values())
clean_text = '\n'.join(clean_lines) + '\n'

env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)
make_base = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
sp.run(make_base + ['mrproper'], cwd=src_dir, env=env, check=True, timeout=120)
(src_dir / '.config').write_text(clean_text)
sp.run(make_base + ['olddefconfig'], cwd=src_dir, env=env, check=True, timeout=120)

# Also verify git apply --check on a truly clean tree (our patch was already in clean_text? no, mrproper does NOT touch tracked source files, patch still applied; check source compiles)
log = Path('/tmp/clean-public-738-build2.log').open('w')
print('Compiling Image and CSOT DTB from clean tree...', flush=True)
r2 = sp.run(make_base + ['-j8', 'Image', 'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-csot.dtb'], cwd=src_dir, env=env, stdout=log, stderr=sp.STDOUT, timeout=1800)
print('Clean build return code:', r2.returncode)
if r2.returncode != 0:
    lines = Path('/tmp/clean-public-738-build2.log').read_text().splitlines()
    errs = [l for l in lines if 'error:' in l or 'Error' in l]
    print('\n'.join(errs[:25]))
    print('\n'.join(lines[-25:]))
    raise SystemExit(1)

img = src_dir / 'arch/arm64/boot/Image'
dtb = src_dir / 'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-csot.dtb'
print('PROVEN CLEAN BUILD SUCCESS: Image bytes =', img.stat().st_size, 'magic =', img.read_bytes()[56:60], '; CSOT dtb bytes =', dtb.stat().st_size)

public_out = Path('/mnt/e/AI2/tmp/elish-public-release-assets')
public_out.mkdir(parents=True, exist_ok=True)
shutil.copyfile(img, public_out / 'Image-7.3.8-elish-rcpc-pac')
shutil.copyfile(dtb, public_out / 'sm8250-xiaomi-elish-csot.dtb')
shutil.copyfile(src_dir / '.config', REPO / 'kernel/configs/defconfig-elish-7.3.8.config')
print('Saved verified config and built test Image to release staging.')
