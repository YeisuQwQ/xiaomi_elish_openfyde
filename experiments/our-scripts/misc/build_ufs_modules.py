from pathlib import Path
import subprocess as s
import os

W = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

# Set UFS core & qcom host to =m (module) so they load cleanly on demand instead of blocking early boot!
s.run([str(W/'scripts/config'), '--file', str(W/'.config'), '--module', 'SCSI_UFSHCD', '--module', 'SCSI_UFS_QCOM'], cwd=W, env=env, check=True)
s.run(['scripts/config', '--file', str(W/'.config'), '--module', 'SCSI_UFSHCD_PLATFORM'], cwd=W, env=env, check=True)
args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
s.run(args + ['olddefconfig'], cwd=W, env=env, check=True)
for l in (W/'.config').read_text().splitlines():
    if 'SCSI_UFS' in l:
        print(l)

# Prepare modules_prepare to build external/in-tree modules cleanly without full rebuild
s.run(args + ['modules_prepare'], cwd=W, env=env, check=True, timeout=300)

# Build core ufs & host ufs modules
for subdir in ['drivers/ufs/core', 'drivers/ufs/host']:
    p = W/subdir
    s.run(['make', '-C', str(W), 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'M=' + str(p.relative_to(W)), 'modules'], cwd=W, env=env, capture_output=True, timeout=300)
    kos = list(p.glob('*.ko'))
    print(f'Modules in {subdir}:', [k.name for k in kos])

# Collect all built ufs .ko into E: folder
out_dir = Path('/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules')
out_dir.mkdir(parents=True, exist_ok=True)
import shutil
for p in W.rglob('*.ko'):
    if 'ufs' in p.name.lower() or 'scsi' in str(p).lower() and 'ufs' in p.name:
        shutil.copyfile(p, out_dir/p.name)
        print('Copied module to E:', p.name, p.stat().st_size)

# List all .ko in drivers/ufs and check vermagic with modinfo
for ko in out_dir.glob('*.ko'):
    r = s.run(['modinfo', str(ko)], capture_output=True, text=True)
    vm = [l for l in r.stdout.splitlines() if l.startswith('vermagic:') or l.startswith('depends:')]
    print(ko.name, vm)
