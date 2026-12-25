import subprocess, time, os
from pathlib import Path

t0 = time.time()
out_parent = Path('/home/yeisu/k738')
out_parent.mkdir(parents=True, exist_ok=True)
# Extract to /home/yeisu/k738 (WSL ext4, fast!)
r = subprocess.run(['tar', '-xf', '/mnt/e/AI2/linux-elish-7.3.8.tar', '-C', str(out_parent)], capture_output=True, text=True, timeout=900)
print(f'extract rc={r.returncode} in {time.time()-t0:.1f}s', r.stderr[:500])
src = out_parent/'linux-elish-7.3.8'
print('src Makefile head:')
print((src/'Makefile').read_text()[:300])
print('DTS files:', [p.name for p in (src/'arch/arm64/boot/dts/qcom').glob('*elish*')])
