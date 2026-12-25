from pathlib import Path
import os
import shutil
import subprocess as sp
import time

source = Path(os.environ.get('ELISH_KERNEL_SOURCE', './linux-elish-7.3.8')).resolve()
output = Path(os.environ.get('ELISH_MODULE_OUTPUT', './out/modules')).resolve()
env = {**os.environ, 'LC_ALL': 'C'}
for key in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(key, None)
config = [str(source / 'scripts/config'), '--file', str(source / '.config')]
for symbol in ('SCSI_UFSHCD', 'SCSI_UFSHCD_PLATFORM', 'SCSI_UFS_QCOM'):
    sp.run(config + ['--module', symbol], cwd=source, env=env, check=True)
sp.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=source, env=env, check=True, timeout=120)
start = time.time()
result = sp.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image'], cwd=source, env=env, capture_output=True, text=True, timeout=900)
print(f'Image build rc={result.returncode} elapsed={time.time() - start:.1f}s')
if result.returncode:
    print(result.stdout[-3000:])
    raise SystemExit(result.returncode)
output.mkdir(parents=True, exist_ok=True)
for subdirectory in ('drivers/ufs/core', 'drivers/ufs/host'):
    sp.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', f'M={subdirectory}', 'modules'], cwd=source, env=env, check=True, timeout=300)
for module in source.glob('drivers/ufs/**/*.ko'):
    if module.name in {'ufshcd-core.ko', 'ufshcd-pltfrm.ko', 'ufs-qcom.ko'}:
        shutil.copyfile(module, output / module.name)
        print('built', module.name, module.stat().st_size)
