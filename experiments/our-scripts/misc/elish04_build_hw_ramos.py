import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, '/mnt/e/AI2/tmp')
import elish04_build as b
import elish04_clean_build as cb
from elish04_userland_build import patch_head

OUT = Path(sys.argv[1]).resolve()
WORK = cb.WORK

cb.restore_files()
cb.patch_kernel()
patch_head()

drm_f = WORK/'drivers/gpu/drm/drm_gem.c'
orig_source_drm = Path(str(WORK) + '/../../..')
# Restore pristine drm_gem.c from SOURCE before applying our minimal change
import shutil as _sh
source_tree = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/linux-src')
if not (source_tree/'drivers/gpu/drm/drm_gem.c').exists():
 source_tree = Path(__import__('elish04_build').WORK if hasattr(__import__('elish04_build'),'WORK') else '') 
# Use git show HEAD:drivers/gpu/drm/drm_gem.c from SOURCE pinned repo in cb
import elish04_clean_build as _cb
dt = _sh.copyfile(str(_cb.SOURCE/'drivers/gpu/drm/drm_gem.c'), str(drm_f))
os.utime(drm_f, None)
dtxt = drm_f.read_text()
dold = "\tif (!drm_vma_node_is_allowed(node, priv)) {"
b.require(dold in dtxt, 'drm_vma_node_is_allowed anchor')
dtxt = dtxt.replace(dold, "\tif (0 && !drm_vma_node_is_allowed(node, priv)) {", 1)
drm_f.write_text(dtxt)


init_c = WORK/'arch/arm64/mm/init.c'
it = init_c.read_text()
anchor = '\t/*\n\t * Register the kernel text, kernel data, initrd, and initial'
b.require(anchor in it, 'init.c memblock anchor')
it = it.replace(anchor, '\tmemblock_reserve(0xb0000000UL, 0x400000UL);\n\n' + anchor, 1)
init_c.write_text(it)

hybrid = OUT/'hybrid.dtb'
cb.build_dtb(hybrid)

import subprocess as _sp
# Find panel node with rotation and set to 0
nodes = _sp.run(['fdtget', '-l', str(hybrid)], capture_output=True, text=True).stdout.splitlines()
for nd in nodes:
    props = _sp.run(['fdtget', '-p', str(hybrid), nd], capture_output=True, text=True).stdout
    if 'rotation' in props.split() and ('panel' in nd or 'dsi' in nd.lower()):
        _sp.run(['fdtput', '-t', 'x', str(hybrid), nd, 'rotation', '0x00'], check=True)
        print('Set rotation=0 on DTB node', nd)

subprocess.run(['fdtput', '-ts', str(hybrid), '/soc@0/usb@a6f8800/usb@a600000', 'dr_mode', 'peripheral'], check=True)
dtb = WORK/'arch/arm64/boot/dts/qcom/elish-embed.dtb'
asm = WORK/'arch/arm64/kernel/elish_dtb.S'
shutil.copyfile(hybrid, dtb)
asm.write_text('.section .rodata\n.balign 8\n.global __elish_dtb\n__elish_dtb:\n.incbin "arch/arm64/boot/dts/qcom/elish-embed.dtb"\n')
mk = WORK/'arch/arm64/kernel/Makefile'
if 'elish_dtb.o' not in mk.read_text():
    mk.write_text(mk.read_text() + '\nobj-y += elish_dtb.o\n')
os.utime(asm, None)
os.utime(dtb, None)

env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)
args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
b.run([WORK/'scripts/config', '--file', WORK/'.config', '--set-str', 'INITRAMFS_SOURCE', str(OUT/'mesa.cpio.gz')], cwd=WORK)
b.run(args + ['olddefconfig'], cwd=WORK, env=env)
with (OUT/'build-hw.log').open('w') as log:
    subprocess.run(args + ['-j8', 'Image'], cwd=WORK, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=3600)

hw = OUT/'Image-hardware'
shutil.copyfile(WORK/'arch/arm64/boot/Image', hw)
raw = hw.read_bytes()
b.require((OUT/'mesa.cpio.gz').read_bytes() in raw, 'initramfs embedded')
b.require(hybrid.read_bytes() in raw, 'hybrid dtb embedded')
s = {'hardware_image': str(hw), 'hardware_sha256': b.sha(hw), 'hardware_bytes': len(raw),
     'ramdisk_sha256': b.sha(OUT/'mesa.cpio.gz'), 'ramdisk_bytes': (OUT/'mesa.cpio.gz').stat().st_size}
(OUT/'slim-kernel.json').write_text(json.dumps(s, indent=2) + '\n')
print(json.dumps(s, indent=2), flush=True)
