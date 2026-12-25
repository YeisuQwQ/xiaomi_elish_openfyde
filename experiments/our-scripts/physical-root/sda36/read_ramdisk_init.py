from pathlib import Path
import json, subprocess as s, zlib

d = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
s_manifest = json.loads((d/'slim-kernel.json').read_text())
rname = s_manifest.get('ramdisk_name', 'mesa.cpio.gz')
print('ramdisk_name =', rname)
rd = (d/rname).read_bytes()
print('first bytes', rd[:4].hex(), 'size', len(rd))
try:
    data = zlib.decompressobj(16+zlib.MAX_WBITS).decompress(rd)
except Exception as e:
    print('zlib err', e)
    data = rd
Path('/tmp/rd.cpio').write_bytes(data)
s.run(['bash', '-c', 'rm -rf /tmp/rd-src; mkdir -p /tmp/rd-src; cd /tmp/rd-src; cpio -idmu < /tmp/rd.cpio >/dev/null 2>&1'], check=False)
for p in sorted(Path('/tmp/rd-src').rglob('*')):
    if p.is_file() and p.stat().st_size < 150000:
        try:
            t = p.read_text()
            if t.startswith('#!') or p.name == 'init':
                print(f'=== {p.relative_to("/tmp/rd-src")} ({p.stat().st_size} bytes) ===')
                print(t[:20000])
        except Exception:
            pass
