from pathlib import Path
import subprocess as sp
repo = Path('/home/yeisu/chromaos-port/xiaomi-elish-linux')
r = sp.run(['git','ls-files'], cwd=repo, capture_output=True, text=True, check=True)
exts = ('.sh', '.py', '.c', '.h', '.conf', '.cfg', '.ini', '.service', '.timer', '.target', '.rules', '.yaml', '.yml', '.toml', '.dts', '.dtsi', '.patch', '.md', '.txt', '.json', '.desktop', '.cfg')
keep, skip = [], []
for f in r.stdout.splitlines():
    p = repo / f
    name = p.name
    if '/firmware/' in '/' + f or f.startswith('firmware/') or name.endswith(('.img', '.bin', '.fw', '.wmfw', '.efi', '.EFI', '.mbn', '.so', '.o', '.ko', '.tar.gz', '.zst', '.raw')) or name == 'sensors_registry':
        skip.append(f)
        continue
    if name in ('README.md', 'README_EN.md', 'LICENSE', 'Makefile', 'config', '.gitignore') or name.endswith(exts) or p.suffix == '':
        # verify text
        try:
            data = p.read_bytes()
            if b'\x00' in data[:8192]:
                skip.append(f); continue
            keep.append(f)
        except Exception:
            skip.append(f)
    else:
        skip.append(f)
print('keep count', len(keep), 'skip count', len(skip))
for f in keep: print('KEEP', f)
print('--- non-firmware skips ---')
for f in skip:
    if not f.startswith('firmware/hexagonfs/') and not f.startswith('firmware/cirrus/'):
        print('SKIP', f)
