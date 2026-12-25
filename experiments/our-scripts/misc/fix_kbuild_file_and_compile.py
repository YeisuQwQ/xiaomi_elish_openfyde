from pathlib import Path
import subprocess as sp, os

src = Path('/tmp/public-build-test-738/linux-elish-7.3.8')
ki = (src/'scripts/Kbuild.include').read_text()
for i, l in enumerate(ki.splitlines()):
    if 'kbuild-file' in l:
        print(f'Kbuild.include:{i+1}: {l}')

# Find how live tree generated unistd_64.h: check include/uapi/Kbuild or arch/arm64/include/asm/Kbuild
for rel in ('include/uapi/Kbuild', 'arch/arm64/include/asm/Kbuild', 'scripts/Makefile.build'):
    p = src/rel
    if p.is_file():
        t = p.read_text()
        for i, l in enumerate(t.splitlines()):
            if 'kbuild-file' in l or 'asm-headers' in l or 'Kbuild' in l and 'include' in l:
                print(f'{rel}:{i+1}: {l}')

# Run make uapi-asm-generic with explicit kbuild-file=arch/arm64/include/uapi/asm/Kbuild to prove it works
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'): env.pop(k, None)
make_base = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
r = sp.run(make_base + ['uapi-asm-generic', 'kbuild-file=arch/arm64/include/uapi/asm/Kbuild'], cwd=src, env=env, capture_output=True, text=True, timeout=60)
print('uapi-asm-generic with kbuild-file override rc:', r.returncode, r.stdout[-500:], r.stderr[-500:])
print('unistd_64.h generated?', (src/'arch/arm64/include/generated/uapi/asm/unistd_64.h').is_file())

# Test patch to top-level Makefile line 1448 to pass kbuild-file=arch/$(SRCARCH)/include/uapi/asm/Kbuild (and asm to arch/$(SRCARCH)/include/asm/Kbuild)
mk_p = src/'Makefile'
mk_t = mk_p.read_text()
old_u = '\t$(Q)$(MAKE) $(asm-generic)=arch/$(SRCARCH)/include/generated/uapi/asm \\\n\t\tgeneric=include/uapi/asm-generic'
new_u = '\t$(Q)$(MAKE) $(asm-generic)=arch/$(SRCARCH)/include/generated/uapi/asm \\\n\t\tgeneric=include/uapi/asm-generic kbuild-file=arch/$(SRCARCH)/include/uapi/asm/Kbuild'
assert old_u in mk_t
mk_p.write_text(mk_t.replace(old_u, new_u, 1))
old_a = '\t$(Q)$(MAKE) $(asm-generic)=arch/$(SRCARCH)/include/generated/asm \\\n\t\tgeneric=include/asm-generic'
new_a = '\t$(Q)$(MAKE) $(asm-generic)=arch/$(SRCARCH)/include/generated/asm \\\n\t\tgeneric=include/asm-generic kbuild-file=arch/$(SRCARCH)/include/asm/Kbuild'
assert old_a in mk_t
mk_p.write_text(mk_p.read_text().replace(old_a, new_a, 1))
# Clean generated headers so kbuild regenerates them cleanly using the proper generic-y from Kbuild too
import shutil
shutil.rmtree(src/'arch/arm64/include/generated', ignore_errors=True)
shutil.rmtree(src/'include/generated', ignore_errors=True)

log = Path('/tmp/clean-public-738-build4.log').open('w')
print('Compiling full Image + CSOT dtb with kbuild-file fix...', flush=True)
r2 = sp.run(make_base + ['-j8', 'Image', 'qcom/sm8250-xiaomi-elish-csot.dtb'], cwd=src, env=env, stdout=log, stderr=sp.STDOUT, timeout=1800)
print('Build rc:', r2.returncode)
if r2.returncode != 0:
    lines = Path('/tmp/clean-public-738-build4.log').read_text(errors='replace').splitlines()
    print('\n'.join([l for l in lines if 'error:' in l or 'Error' in l][:20]))
    print('\n'.join(lines[-20:]))
    raise SystemExit(1)
img = src/'arch/arm64/boot/Image'
print('SUCCESS Image size:', img.stat().st_size, 'magic:', img.read_bytes()[56:60])
