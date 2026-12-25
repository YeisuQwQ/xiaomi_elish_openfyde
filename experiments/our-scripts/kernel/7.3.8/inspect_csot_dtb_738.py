import subprocess as s
from pathlib import Path

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
dtb = SRC/'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-csot.dtb'
dts = s.run(['dtc', '-I', 'dtb', '-O', 'dts', str(dtb)], capture_output=True, text=True).stdout
print('dts length:', len(dts))
# Print root memory node:
import re
m = re.search(r'memory@[0-9a-f]+\s*\{[^}]+\}', dts)
print('memory node:', m.group() if m else 'NO memory@ node')
m2 = re.search(r'\n\tmemory\s*\{[^}]+\}', dts)
print('memory node2:', m2.group() if m2 else 'none')

# Check compatible and model:
for l in dts.splitlines()[:15]:
    print(l)

# Check usb controller node(s)
for node in ['usb@a600000', 'usb@a6f8800', 'usb@8c00000']:
    i = dts.find(node)
    if i >= 0:
        print(f'--- {node} ---')
        print(dts[i:i+900])
