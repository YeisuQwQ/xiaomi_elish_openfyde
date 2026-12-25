from pathlib import Path
import hashlib
import re
import subprocess
import sys

root = Path(__file__).resolve().parents[2]
allowed = {'.md', '.sh', '.py', '.c', '.h', '.dts', '.dtsi', '.patch', '.json', '.yml', '.yaml', '.toml', '.gitignore', ''}
blocked = re.compile(r'(?i)(BEGIN (?:RSA|OPENSSH|EC) PRIVATE KEY|(?:^|[\s"\'=])(?:/home/[^\s"\']+|[A-Z]:\\[^\s"\']+)|id_ed25519)')
bad = []
large = []
for path in root.rglob('*'):
    if not path.is_file() or '.git' in path.parts:
        continue
    if path.stat().st_size > 5 * 1024 * 1024:
        large.append((path.relative_to(root).as_posix(), path.stat().st_size))
    if path.suffix not in allowed:
        bad.append((path.relative_to(root).as_posix(), 'extension'))
    if path.stat().st_size < 2 * 1024 * 1024:
        text = path.read_text(encoding='utf-8', errors='ignore')
        if blocked.search(text):
            bad.append((path.relative_to(root).as_posix(), 'sensitive-looking text'))
print('files=', sum(1 for p in root.rglob('*') if p.is_file() and '.git' not in p.parts))
print('large=', large)
print('bad=', bad)
if large or bad:
    raise SystemExit(1)
for command in (['git','diff','--check'], ['git','status','--short','--untracked-files=all']):
    print(subprocess.run(command,cwd=root,capture_output=True,text=True,check=True).stdout)
