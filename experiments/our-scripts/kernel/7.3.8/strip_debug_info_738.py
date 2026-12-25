from pathlib import Path
import subprocess as s, os, sys

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
D = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

# Disable DEBUG_INFO & DEBUG_INFO_BTF & LTO so unstripped Image is compact (~22MB) with MZ header
scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
for sym in ['DEBUG_INFO', 'DEBUG_INFO_BTF', 'DEBUG_INFO_DWARF5', 'DEBUG_INFO_DWARF_TOOLCHAIN_DEFAULT']:
    s.run(scfg + ['--disable', sym], cwd=SRC, env=env, check=True)
s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)
print('DEBUG_INFO lines:', [l for l in (SRC/'.config').read_text().splitlines() if 'DEBUG_INFO' in l])

# Build unstripped Image (vmlinux without debug info is small, OBJCOPY Image is small!)
# Also enable embedded DTB via elish_dtb.S so our verified DTB (with real memory size & USB peripheral & UFS) is used! Check if 7.3.8 head.S uses embedded __elish_dtb? No, ABL passes its own FDT (which has proper memory size from bootloader!).
# Actually ABL passes vendor DTB (MIUI device tree, which may differ in panel compat from mainline!). Better embed CSOT mainline DTB like our working kernel did (elish_dtb.o + elish04_select_fdt)!
# Wait: our working kernel 7.3.0 replaced FDT in setup.c via `elish04_select_fdt`? Earlier clean_build checked `b'elish04_select_fdt' not in raw` -> clean_build uses FDT from ABL OR dtb appended? Let's check how 7.3.0 Image got __elish_dtb:
# Earlier build script compiled `arch/arm64/kernel/elish_dtb.S` into kernel and `setup.c` or `head.S` read `__elish_dtb`!
# Let's check 7.3.0 traps/setup.c how __elish_dtb is used in working kernel source:
old_src = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
for rel in ['arch/arm64/kernel/setup.c', 'arch/arm64/kernel/head.S', 'arch/arm64/kernel/setup.c']:
    p = old_src/rel
    if p.exists():
        txt = p.read_text(errors='replace')
        for i, l in enumerate(txt.splitlines()):
            if 'elish_dtb' in l or '__elish_dtb' in l:
                print(f'OLD {rel}:{i}: {l}')
s.run(['grep', '-rn', '__elish_dtb', str(old_src/'arch/arm64')], check=False)

# Build unstripped Image only
r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image'], cwd=SRC, env=env, capture_output=True, text=True, timeout=1800)
print('make Image rc', r.returncode)
if r.returncode != 0:
    print(r.stdout[-1500:])
    raise SystemExit(1)
kbytes = (SRC/'arch/arm64/boot/Image').read_bytes()
print('New unstripped Image size:', len(kbytes), 'magic @56:', kbytes[56:60])
