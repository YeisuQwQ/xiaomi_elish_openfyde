from pathlib import Path
import tarfile

src = Path('/tmp/public-build-test-738/linux-elish-7.3.8')
live = Path('/home/yeisu/k738/linux-elish-7.3.8')
for label, root in (('CLEAN TAR EXTRACT', src), ('LIVE BUILD TREE', live)):
    d = root / 'arch/arm64/include/uapi/asm'
    print(f'=== {label}: {d} ===')
    print(sorted(p.name for p in d.iterdir()))
    for fn in ('Kbuild', 'Makefile'):
        f = d / fn
        if f.exists():
            print(f'--- {fn} ---')
            print(f.read_text())

with tarfile.open('/mnt/e/AI2/linux-elish-7.3.8.tar', 'r') as t:
    members = [m.name for m in t.getmembers() if m.name.startswith('linux-elish-7.3.8/arch/arm64/include/') and ('Makefile' in m.name or 'Kbuild' in m.name)]
    print('TAR Kbuild/Makefile files under arm64/include:', members)
