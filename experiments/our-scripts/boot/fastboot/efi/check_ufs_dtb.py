from pathlib import Path
import subprocess as s

dtb = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/hybrid.dtb')
dts = s.run(['dtc', '-I', 'dtb', '-O', 'dts', str(dtb)], capture_output=True, text=True).stdout
lines = dts.splitlines()
for i, l in enumerate(lines):
    if 'ufs@' in l.lower() or '1d84000' in l or 'ufshc' in l.lower():
        print('--- UFS node context ---')
        for j in range(i, min(len(lines), i+45)):
            print(lines[j])
            if 'status' in lines[j]:
                break
