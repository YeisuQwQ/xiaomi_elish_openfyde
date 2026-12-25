from pathlib import Path
import subprocess as s

old_w = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
r = s.run(['llvm-readelf', '-S', str(old_w/'vmlinux')], capture_output=True, text=True)
print('=== 7.3.0 vmlinux sections (head & data) ===')
for l in r.stdout.splitlines():
    if any(k in l for k in ['.text', '.rodata', '.data', 'init.', 'BTF', 'rela', 'bug']):
        print(l)

# Check size of built objects & built-in archives in 7.3.8 drivers/
r2 = s.run(['du', '-sh', '/home/yeisu/k738/linux-elish-7.3.8/drivers/*'], capture_output=True, text=True)
print('=== 7.3.8 drivers size ===')
lines = sorted(r2.stdout.splitlines(), key=lambda l: int(l.split()[0].replace('M','').replace('K','0.001').replace('G','1000')) if l.split()[0][-1] in 'MGK' else 0, reverse=True)
# Sort by raw bytes better:
items = []
for l in r2.stdout.splitlines():
    sz, p = l.split('\t', 1)
    items.append((sz, p))
for sz, p in items[:25]:
    print(sz, p)
