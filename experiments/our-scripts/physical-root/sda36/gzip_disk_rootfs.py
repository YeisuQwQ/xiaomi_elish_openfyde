from pathlib import Path
import gzip, hashlib

src = Path('/home/yeisu/disk-build-elish/rootfs.ext4')
dst = Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install/rootfs-for-dd.ext4.gz')
with dst.open('wb') as out:
    with gzip.GzipFile(filename='', mode='wb', fileobj=out, compresslevel=3, mtime=0) as g:
        with src.open('rb') as f:
            while True:
                b = f.read(16*1024*1024)
                if not b:
                    break
                g.write(b)
h = hashlib.sha256(src.read_bytes()).hexdigest()
print('gz size:', dst.stat().st_size, 'raw sha256:', h)
Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install/rootfs-sha.txt').write_text(h)
