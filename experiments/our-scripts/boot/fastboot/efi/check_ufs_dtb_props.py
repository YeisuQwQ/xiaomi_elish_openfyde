from pathlib import Path
import subprocess as s

# Compare UFS DTB properties in our hybrid.dtb vs original elish DTB used by mainline (xiaomi-elish-linux)
dts = s.run(['dtc', '-I', 'dtb', '-O', 'dts', '/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/hybrid.dtb'], capture_output=True, text=True).stdout
i = dts.find('ufshc@1d84000')
print(dts[i:i+2200])
# Also check ufs phy node
j = dts.find('phy@1d87000')
print(dts[j:j+1200])
