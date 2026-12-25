from pathlib import Path
import subprocess as s, os

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
s.run(scfg + ['--disable', 'SUSPEND', '--disable', 'HIBERNATION'], cwd=SRC, env=env, check=True)
s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)
cfg = (SRC/'.config').read_text()
print('SUSPEND config:', [l for l in cfg.splitlines() if l == 'CONFIG_SUSPEND=y' or 'CONFIG_SUSPEND is not set' in l])

# Build Image and DTB (must pass `Image` and `dtbs` without O= issues: run make Image then make dtbs or use Makefile path `arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-csot.dtb`? Earlier `arch/arm64/boot/dts/qcom/...` failed because top Makefile prepends arch/arm64/boot/dts/ to target! Correct target is `qcom/sm8250-xiaomi-elish-csot.dtb` or simply `dtbs`)
with Path('/home/yeisu/k738-build4.log').open('w') as lg:
    r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8',
               'Image', 'dtbs'], cwd=SRC, env=env, stdin=s.DEVNULL, stdout=lg, stderr=s.STDOUT, timeout=1800)
print('BUILD RC =', r.returncode)
if r.returncode != 0:
    lines = Path('/home/yeisu/k738-build4.log').read_text().splitlines()
    print('\n'.join([l for l in lines if 'Error' in l or 'error:' in l][:15]))
    raise SystemExit(1)

# Find built csot dtb:
dtbs = list((SRC/'arch/arm64/boot/dts/qcom').glob('*elish*csot*.dtb'))
print('Found built elish dtbs:', [(p.name, p.stat().st_size) for p in dtbs])
csot_dtb = next(p for p in dtbs if p.name == 'sm8250-xiaomi-elish-csot.dtb')
print('csot dtb size:', csot_dtb.stat().st_size)

# Inspect DTB usb and ufs properties to make sure USB works as peripheral on Type-C:
dts = s.run(['dtc', '-I', 'dtb', '-O', 'dts', str(csot_dtb)], capture_output=True, text=True).stdout
import re
for node_name in ['usb@a600000', 'usb@a6f8800', 'ufshc@1d84000']:
    i = dts.find(node_name)
    if i >= 0:
        seg = dts[i:i+1400]
        print(f'--- {node_name} ---')
        for l in seg.splitlines()[:35]:
            if any(k in l for k in ['status', 'dr_mode', 'compatible', 'maximum-speed', 'phys', 'vcc', 'reg =']):
                print('  ', l.strip())
