from pathlib import Path
import subprocess as s
import os, shutil

W = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
print('core Makefile:', (W/'drivers/ufs/core/Makefile').read_text())
print('host Makefile:', (W/'drivers/ufs/host/Makefile').read_text()[:800])

# In-tree modules with obj-m must be built via `make drivers/ufs/core/ufshcd-core.ko` etc. Let's run make with M without subdir filter using scripts/Makefile.build:
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

targets = []
for sub, names in [('drivers/ufs/core', ['ufshcd-core.ko', 'ufs-core.ko', 'ufshcd.ko']), ('drivers/ufs/host', ['ufs-qcom.ko', 'ufshcd-qcom.ko'])]:
    mk = (W/sub/'Makefile').read_text()
    import re
    for m in re.finditer(r'obj-\$\(CONFIG_[A-Z0-9_]+\)\s*\+=\s*([^\n]+)', mk):
        for tok in m.group(1).split():
            if tok.endswith('.o'):
                targets.append(f'{sub}/{tok[:-2]}.ko')

print('Target .ko names:', targets)
r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false'] + targets, cwd=W, env=env, capture_output=True, text=True, timeout=300)
print('make rc:', r.returncode)
print(r.stdout[-1500:])
print(r.stderr[-1000:])

out_dir = Path('/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules')
out_dir.mkdir(parents=True, exist_ok=True)
for t in targets:
    p = W/t
    if p.exists():
        shutil.copyfile(p, out_dir/p.name)
        print('Copied', p.name, p.stat().st_size)
