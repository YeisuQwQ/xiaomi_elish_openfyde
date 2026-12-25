from pathlib import Path

for fn in ['738real_console-ramoops-0.bin', '738real_pmsg-ramoops-0.bin']:
    b = Path(r'E:\AI2\tmp\\' + fn).read_bytes()
    txt = b.decode('utf-8', 'replace')
    print(f'=== {fn} ({len(b)} bytes) ===')
    if 'console' in fn:
        print(repr(txt))
    lines = []
    for chunk in txt.split('\x00'):
        for line in chunk.splitlines():
            line = line.strip()
            if len(line) > 4 and sum(1 for c in line if 32 <= ord(c) < 127) / len(line) > 0.8:
                lines.append(line)
    print('Printable lines:', len(lines))
    for l in lines[:80]:
        print('  ', l[:200])
