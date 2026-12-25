from pathlib import Path
import subprocess as sp, os, json

chroma = Path('/home/yeisu/chromaos-port/ChromaOS')
print('=== ChromaOS top ===')
for p in sorted(chroma.iterdir()):
    if p.name != '.git':
        print(('dir ' if p.is_dir() else 'file'), p.name)

print('=== ChromaOS elish matches ===')
r = sp.run(['grep', '-ril', 'elish', '.', '--exclude-dir=.git'], cwd=chroma, capture_output=True, text=True, timeout=30)
print(r.stdout[:8000])

print('=== ChromaOS git log 15 ===')
r = sp.run(['git', 'log', '--oneline', '-15'], cwd=chroma, capture_output=True, text=True)
print(r.stdout)

print('=== xiaomi-elish-linux diff ===')
r = sp.run(['git', 'diff'], cwd=Path('/home/yeisu/chromaos-port/xiaomi-elish-linux'), capture_output=True, text=True)
print(r.stdout)
print('=== xiaomi-elish-linux git ls-files count ===')
r = sp.run(['git', 'ls-files'], cwd=Path('/home/yeisu/chromaos-port/xiaomi-elish-linux'), capture_output=True, text=True)
files = r.stdout.splitlines()
print('tracked count:', len(files))
for f in files[:200]:
    print(' ', f)
