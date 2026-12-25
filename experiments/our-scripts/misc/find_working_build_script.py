from pathlib import Path

for p in sorted(Path('/mnt/e/AI2/tmp').glob('build_v*.py')):
    print(p, p.stat().st_size)
for p in sorted(Path('/mnt/e/AI2/tmp').glob('*pre-desktop*')):
    print('pre-desktop tmp:', p)
