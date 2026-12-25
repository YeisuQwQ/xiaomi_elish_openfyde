from pathlib import Path
import subprocess as sp, os, shutil, tarfile, difflib

work = Path('/tmp/proof-build-738-clean')
if work.exists():
    shutil.rmtree(work)
work.mkdir()

REPO = Path('/mnt/e/AI2/xiaomi_elish_openfyde')
k738 = Path('/home/yeisu/k738/linux-elish-7.3.8')

# Extract original clean tar
with tarfile.open('/mnt/e/AI2/linux-elish-7.3.8.tar', 'r') as t:
    t.extractall(work, filter='fully_trusted')
src = work / 'linux-elish-7.3.8'

# 1. Fix syscall_64.tbl dependency cleanly: create a symlink (tracked via git) or patch Makefile.syscalls to map 64 -> scripts/syscall.tbl?
# Cleanest upstream-correct way: symlink arch/arm64/tools/syscall_64.tbl -> ../../../scripts/syscall.tbl
link = src / 'arch/arm64/tools/syscall_64.tbl'
link.symlink_to('../../../scripts/syscall.tbl')
assert link.exists(), 'Symlink target resolution failed: ../../../scripts/syscall.tbl?'
# Verify relative path from arch/arm64/tools: ../.. -> arch/arm64, ../../.. -> src root; ../../../scripts/syscall.tbl is correct!

# Generate patch 0000 for Makefile/asm-generic mapping so users don't rely on symlinks (symlinks in git work on Linux, fail on Windows without symlink privs).
# Better: patch scripts/Makefile.asm-headers so `$(obj)/unistd_%.h` depends on explicit per-ABI table file using filter:
# Replace `$(obj)/unistd_%.h: $(syscalltbl)` with mapping that resolves `common` ABI to scripts/syscall.tbl when $(syscalltbl) has % wildcard and target file missing.
ms_mk = (src/'scripts/Makefile.asm-headers').read_text()
# Cleanest minimal upstream-compatible fix: in Makefile.asm-headers, add 3 lines after Makefile.syscalls include:
# Define resolved syscall table paths for %.tbl wildcards
extra_rule = '''
# Map missing architecture-specific %.tbl tables (e.g. arm64 64-bit table) to generic scripts/syscall.tbl
ifeq ($(wildcard $(subst %,64,$(syscalltbl))),)
ifeq ($(findstring %,$(syscalltbl)),)
else
$(obj)/unistd_64.h: scripts/syscall.tbl
$(obj)/unistd_table_64.h $(obj)/syscall_table_64.h: scripts/syscall.tbl
endif
endif
'''
# Simpler and rock-solid: append a specific prerequisite rule for unistd_64.h using scripts/syscall.tbl and remove the broken pattern prereq on line:
# Actually GNU make merges multiple prerequisites for same target: if we override `syscalltbl` pattern only for non-existent target via adding explicit rule to $(syscalltbl) when missing, e.g.:
# Provide a rule in Makefile.syscalls: `arch/arm64/tools/syscall_64.tbl: scripts/syscall.tbl` + copy? Creating a phony copy target in scripts/Makefile.asm-headers is cleanest:
orig_ms = (src/'scripts/Makefile.asm-headers').read_text()
clean_ms = orig_ms.replace(
    '$(obj)/unistd_%.h: $(syscalltbl) $(syshdr) FORCE',
    '# Explicit rule for arm64 common ABI generic table\n'
    if False else
    '$(obj)/unistd_%.h: $(if $(wildcard $(syscalltbl)),$(syscalltbl),scripts/syscall.tbl) $(syshdr) FORCE',
)
# Test this! $(wildcard arch/arm64/tools/syscall_%.tbl) is empty for literal % so falls back to scripts/syscall.tbl for ALL unistd_%.h (arm64 only uses unistd_64.h!)
clean_ms = clean_ms.replace(
    '$(obj)/syscall_table_%.h: $(syscalltbl) $(systbl) FORCE',
    '$(obj)/syscall_table_%.h: $(if $(wildcard $(syscalltbl)),$(syscalltbl),scripts/syscall.tbl) $(systbl) FORCE',
)
diff_ms = ''.join(difflib.unified_diff(orig_ms.splitlines(True), clean_ms.splitlines(True), fromfile='a/scripts/Makefile.asm-headers', tofile='b/scripts/Makefile.asm-headers', n=3))
( REPO / 'kernel/patches/0000-fix-kbuild-generic-syscall-table.patch').write_text(diff_ms, encoding='utf-8', newline='\n')
link.unlink()  # remove symlink before applying patch test
assert not link.exists()

# Apply 0000 patch
r0 = sp.run(['git', 'apply', '--check', str(REPO / 'kernel/patches/0000-fix-kbuild-generic-syscall-table.patch')], cwd=src, capture_output=True, text=True)
print('0000 apply check:', r0.returncode, r0.stderr)
assert r0.returncode == 0
sp.run(['git', 'apply', str(REPO / 'kernel/patches/0000-fix-kbuild-generic-syscall-table.patch')], cwd=src, check=True)

# Apply 0001 patch
r1 = sp.run(['git', 'apply', '--check', str(REPO / 'kernel/patches/0001-elish-7.3.8-rcpc-pac-initmem-drm-orientation.patch')], cwd=src, capture_output=True, text=True)
print('0001 apply check:', r1.returncode, r1.stderr)
assert r1.returncode == 0
sp.run(['git', 'apply', str(REPO / 'kernel/patches/0001-elish-7.3.8-rcpc-pac-initmem-drm-orientation.patch')], cwd=src, check=True)

# Apply verified config
sp.run(['cp', str(k738 / '.config'), str(src / '.config')], check=True)
sp.run(['scripts/config', '--file', '.config', '--set-str', 'INITRAMFS_SOURCE', 'usr/default_cpio_list', '--disable', 'INITRAMFS_FORCE', '--enable', 'CMDLINE_FORCE', '--set-str', 'CMDLINE', 'root=/dev/sda36 rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 console=ttyMSM0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect'], cwd=src, check=True)

env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'): env.pop(k, None)
make_base = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
sp.run(make_base + ['olddefconfig'], cwd=src, env=env, check=True, timeout=120)

log = Path('/tmp/proof-clean-738-build.log').open('w')
print('Starting full clean build from untouched tar + 0000 + 0001...', flush=True)
r = sp.run(make_base + ['-j8', 'Image', 'qcom/sm8250-xiaomi-elish-csot.dtb', 'qcom/sm8250-xiaomi-elish-boe.dtb'], cwd=src, env=env, stdout=log, stderr=sp.STDOUT, timeout=1800)
print('FULL CLEAN BUILD RC:', r.returncode)
if r.returncode != 0:
    lines = Path('/tmp/proof-clean-738-build.log').read_text(errors='replace').splitlines()
    print('\n'.join([l for l in lines if 'error:' in l or 'Error' in l][:25]))
    print('\n'.join(lines[-25:]))
    raise SystemExit(1)

img = src / 'arch/arm64/boot/Image'
csot = src / 'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-csot.dtb'
boe = src / 'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-boe.dtb'
print('PROVEN FULL CLEAN BUILD SUCCESS!')
print('  Image:', img.stat().st_size, 'magic:', img.read_bytes()[56:60])
print('  CSOT dtb:', csot.stat().st_size)
print('  BOE dtb:', boe.stat().st_size)

# Save config and release artifacts for public Release on the PUBLIC repo
stage = Path('/mnt/e/AI2/tmp/elish-public-release-assets')
stage.mkdir(parents=True, exist_ok=True)
shutil.copyfile(img, stage / 'Image-7.3.8-elish-csot-ufs')
shutil.copyfile(csot, stage / 'sm8250-xiaomi-elish-csot.dtb')
shutil.copyfile(boe, stage / 'sm8250-xiaomi-elish-boe.dtb')
shutil.copyfile(src / '.config', REPO / 'kernel/configs/defconfig-elish-7.3.8.config')
shutil.copyfile(src / '.config', stage / 'config-7.3.8-elish')
# Write series file with both patches in order
(REPO / 'kernel/patches/series').write_text(
    '0000-fix-kbuild-generic-syscall-table.patch\n'
    '0001-elish-7.3.8-rcpc-pac-initmem-drm-orientation.patch\n',
    encoding='utf-8', newline='\n',
)
print('Updated series and kernel/configs/defconfig-elish-7.3.8.config from clean compiled tree.')
