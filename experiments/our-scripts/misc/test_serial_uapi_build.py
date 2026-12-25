from pathlib import Path
import subprocess as sp, os

src = Path('/tmp/public-build-test-738/linux-elish-7.3.8')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'): env.pop(k, None)
make_base = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']

# Run make uapi-asm-generic serially
r = sp.run(make_base + ['uapi-asm-generic'], cwd=src, env=env, capture_output=True, text=True, timeout=120)
print('serial uapi-asm-generic rc:', r.returncode)
print('uapi headers now:', sorted(os.listdir(src/'arch/arm64/include/generated/uapi/asm'))[:40])

# Now run parallel prepare0 then Image + dtbs
r2 = sp.run(make_base + ['-j8', 'prepare0'], cwd=src, env=env, capture_output=True, text=True, timeout=300)
print('prepare0 rc:', r2.returncode, r2.stderr[-600:])
log = Path('/tmp/clean-public-738-build3.log').open('w')
r3 = sp.run(make_base + ['-j8', 'Image', 'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-csot.dtb'], cwd=src, env=env, stdout=log, stderr=sp.STDOUT, timeout=1800)
print('Image build rc:', r3.returncode)
if r3.returncode != 0:
    lines = Path('/tmp/clean-public-738-build3.log').read_text(errors='replace').splitlines()
    print('\n'.join([l for l in lines if 'error:' in l or 'Error' in l][:20]))
    print('\n'.join(lines[-20:]))
    raise SystemExit(1)
img = src/'arch/arm64/boot/Image'
print('SUCCESS Image size:', img.stat().st_size, 'magic:', img.read_bytes()[56:60])
