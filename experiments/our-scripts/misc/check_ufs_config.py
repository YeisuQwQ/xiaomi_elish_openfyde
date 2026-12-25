from pathlib import Path

kbuild = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
cfg = (kbuild/'.config').read_text(errors='replace')
for l in cfg.splitlines():
    if 'UFS' in l or 'SCSI' in l or 'MMC_' in l and ('=' in l) or 'BLK_DEV' in l and '=' in l:
        print(l)
