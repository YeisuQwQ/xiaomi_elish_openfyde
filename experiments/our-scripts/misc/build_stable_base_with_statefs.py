from pathlib import Path
import subprocess as s, gzip, hashlib, shutil, os, time

# Find the original WORKING ram-fydeos-gpt.raw.gz (used before my custom build overwrote it, or reconstruct from clean base with proven working ramos-master job!)
# Better: check what base produced the WORKING ram image (`live_730_guest` earlier had elish-master41 and SSH working!).
# That working image was built by v40 or earlier `build_v40*` script from `instrumented-rootfs.img` + original `/etc/init/elish-pre-desktop.conf` + `/sbin/elish-pre-desktop.sh`!
# Let's find the proven `elish-pre-desktop.sh` and its job on WSL:
for p in Path('/home/yeisu/chromaos-port').rglob('*elish-pre-desktop*'):
    print('found pre-desktop file:', p)
for p in Path('/mnt/e/AI2/tmp').glob('build_v4*.py'):
    print('found build script:', p)
