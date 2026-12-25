from pathlib import Path
import subprocess as sp
tar_k = Path('/tmp/public-build-test-738/linux-elish-7.3.8/include/uapi/asm-generic/Kbuild').read_text()
live_k = Path('/home/yeisu/k738/linux-elish-7.3.8/include/uapi/asm-generic/Kbuild').read_text()
print('=== TAR Kbuild full ===')
print(repr(tar_k[-400:]))
print('=== LIVE Kbuild full ===')
print(repr(live_k[-400:]))
import difflib
print('=== DIFF ===')
print(''.join(difflib.unified_diff(tar_k.splitlines(True), live_k.splitlines(True), n=3)))

# Also check why live build succeeded earlier: what is in live generated uapi dir?
live_gen = Path('/home/yeisu/k738/linux-elish-7.3.8/arch/arm64/include/generated/uapi/asm')
print('LIVE generated uapi files:', sorted(p.name for p in live_gen.iterdir())[:50])
# Check cmd file for unistd_64.h in live tree
cmdf = live_gen / '..unistd_64.h.cmd'
print('live unistd cmd exists:', cmdf.is_file())
if cmdf.is_file(): print(cmdf.read_text()[:500])
