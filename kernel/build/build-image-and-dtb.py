from pathlib import Path
import os
import subprocess as sp

source = Path(os.environ.get('ELISH_KERNEL_SOURCE', './linux-elish-7.3.8')).resolve()
env = {**os.environ, 'LC_ALL': 'C'}
for key in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(key, None)
symbols = ['DRM_PANEL_NOVATEK_NT36523', 'TOUCHSCREEN_NT36523_SPI', 'ATH11K', 'ATH11K_PCI', 'SCSI_UFSHCD', 'SCSI_UFS_QCOM', 'POWER_SEQUENCING_QCOM_WCN']
config = [str(source / 'scripts/config'), '--file', str(source / '.config')]
for symbol in symbols:
    result = sp.run(config + ['--state', symbol], cwd=source, env=env, capture_output=True, text=True)
    if result.returncode:
        print('missing config symbol', symbol)
sp.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image', 'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-csot.dtb'], cwd=source, env=env, check=True, timeout=3600)
print(source / 'arch/arm64/boot/Image')
print(source / 'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-csot.dtb')
