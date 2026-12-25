from pathlib import Path
import subprocess as sp, os, shutil

REPO = Path('/mnt/e/AI2/xiaomi_elish_openfyde')
# Test 1: Does our 7.3.8 patch apply cleanly to unmodified linux-elish-7.3.8 tar tree AND compile Image?
# Check whether removing head.S changes (embedded DTB hack) lets 7.3.8 patch apply cleanly to upstream 7.3.8 without needing elish-embed.dtb!
# Our head.S changes were only for embedding __elish_dtb. Standard mainline 7.3.8 uses bootloader DTB (-kernel or bootimg dtb field).
# Let's check what the head.S diff actually was:
import tarfile, difflib
base = Path('/home/yeisu/k738/linux-elish-7.3.8')
with tarfile.open('/mnt/e/AI2/linux-elish-7.3.8.tar', 'r') as t:
    for rel in ['arch/arm64/kernel/head.S', 'arch/arm64/mm/init.c', 'drivers/gpu/drm/drm_connector.c', 'drivers/gpu/drm/drm_gem.c']:
        for m in t:
            if m.name == 'linux-elish-7.3.8/' + rel:
                orig = t.extractfile(m).read().decode()
                cur = (base/rel).read_text()
                print('===', rel, '===')
                print(''.join(difflib.unified_diff(orig.splitlines(True), cur.splitlines(True), n=3)))
                break
