import gzip
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import uuid
from pathlib import Path

LAB = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab')
BASE_IMG = LAB / 'ab-chrome-verbose-6k7w954_/instrumented-rootfs.img'
MESA_BUILD = Path('/home/yeisu/chromaos-port/gpu-usermode-r150/build-mesa')
VK_DEB_X = LAB/'vk-loader-arm64/x/usr/lib/aarch64-linux-gnu'
OUT = LAB / ('ram-rootfs-build-' + hashlib.sha256(b'elish-r150-ram-rootfs-v1').hexdigest()[:8])

SECTOR = 512
STATE_START = 2048
STATE_SECTORS = 524288
ROOT_START = 528384
ROOT_BYTES = 705280 * 4096
ROOT_SECTORS = ROOT_BYTES // SECTOR
TOTAL_SECTORS = ROOT_START + ROOT_SECTORS + 2048


def run(args, timeout=900, log=None):
    p = subprocess.run(list(map(str, args)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True, errors='replace', timeout=timeout, env={**os.environ, 'LC_ALL': 'C'})
    if log:
        Path(log).write_text(p.stdout)
    if p.returncode != 0 and not (str(args[0]) == 'e2fsck' and p.returncode == 1):
        raise RuntimeError(f'{args[0]} failed ({p.returncode}): {p.stdout[-2000:]}')
    return p.stdout


def debugfs(cmds, root, logname):
    f = OUT / logname
    f.write_text('\n'.join(cmds) + '\n')
    out = run(['debugfs', '-w', '-f', f, root], timeout=1800)
    if re.search(r'^(do_write_internal|write|set_inode_field|symlink|ln): (?!.*already exists).*', out, re.M) or re.search(r'Could not allocate', out):
        bad = [l for l in out.splitlines() if re.search(r'^(do_write_internal|write|set_inode_field|symlink):', l) or 'Could not allocate' in l]
        raise RuntimeError(f'debugfs errors: {bad[:8]}')
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    stage = OUT/'stage'
    stage.mkdir(exist_ok=True)
    root_img = OUT/'rootfs.ext4'
    if root_img.exists():
        root_img.unlink()
    shutil.copyfile(BASE_IMG, root_img)
    run(['e2fsck', '-fy', root_img], timeout=900, log=OUT/'fsck-before.log')
    with root_img.open('r+b') as _f:
        _f.truncate(ROOT_BYTES)
    _s = subprocess.run(['resize2fs', root_img], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (OUT/'resize.log').write_text(_s.stdout)

    cmds = []
    def replace_file(src_path, inside, mode=0o755):
        target = Path(src_path)
        name = Path(inside).name
        sname = f'/tmp/e04_stage_{name}'
        cmds.append(f'rm {inside}')
        cmds.append(f'write {target} {sname}')
        cmds.append(f'clri {sname}') if False else None

    writes = {
        '/usr/lib64/libgbm.so.1.0.0': (MESA_BUILD/'src/gbm/libgbm.so.1.0.0', 0o755),
        '/usr/local/lib/gbm/dri_gbm.so': (MESA_BUILD/'src/gbm/backends/dri/dri_gbm.so', 0o755),
        '/usr/lib64/libgallium-25.0.7.so': (MESA_BUILD/'src/gallium/targets/dri/libgallium-25.0.7.so', 0o755),
        '/usr/lib64/libvulkan_freedreno.so': (MESA_BUILD/'src/freedreno/vulkan/libvulkan_freedreno.so', 0o755),
        '/usr/lib64/libvulkan.so.1.4.309': (VK_DEB_X/'libvulkan.so.1.4.309', 0o755),
        '/usr/share/vulkan/icd.d/freedreno_icd.aarch64.json': (stage/'freedreno_icd.aarch64.json', 0o644),
        '/etc/chrome_dev.conf': (stage/'chrome_dev.conf', 0o644),
        '/etc/init/startup.conf': (stage/'startup.conf', 0o644),
    }
    icd = json.loads((MESA_BUILD/'src/freedreno/vulkan/freedreno_icd.aarch64.json').read_text())
    icd['ICD']['library_path'] = '/usr/lib64/libvulkan_freedreno.so'
    (stage/'freedreno_icd.aarch64.json').write_text(json.dumps(icd, indent=2) + '\n')
    (stage/'chrome_dev.conf').write_text('\n'.join([
        '!--use-gl',
        '!--use-angle',
        '!--disable-gpu-compositing',
        '!--disable-features',
        '--use-gl=angle',
        '--use-angle=vulkan',
        '--enable-features=Vulkan',
        '--ignore-gpu-blocklist',
        '--disable-features=FallbackToSWIfGLES3NotSupported',
        '--remote-debugging-port=9229',
        '--enable-logging=stderr',
        'VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/freedreno_icd.aarch64.json',
        'GBM_BACKENDS_PATH=/usr/local/lib/gbm',
        'LD_LIBRARY_PATH=/usr/local/lib/gbm:/usr/lib64',
    ]) + '\n')
    startup_conf = ('description     "System startup script"\n'
                    'author          "chromium-os-dev@chromium.org"\n'
                    'oom score never\n'
                    'start on stopped pre-startup\n'
                    'exec chromeos_startup --verbosity=1 --no-encrypted-stateful\n')
    (stage/'startup.conf').write_text(startup_conf)

    for inside, _ in writes.items():
        parent = str(Path(inside).parent)
        cmds.append(f'rm {inside}')
    cmds.append('mkdir /usr/local')
    cmds.append('mkdir /usr/local/lib')
    cmds.append('mkdir /usr/local/lib/gbm')
    cmds.append('mkdir /usr/share/vulkan')
    cmds.append('mkdir /usr/share/vulkan/icd.d')
    for inside, (src, mode) in writes.items():
        cmds.append(f'write {src} {inside}')
        cmds.append(f'set_inode_field {inside} mode {oct(stat.S_IFREG | mode)}')
        cmds.append(f'set_inode_field {inside} uid 0')
        cmds.append(f'set_inode_field {inside} gid 0')
    cmds.append('rm /usr/lib64/libvulkan.so.1')
    cmds.append('symlink /usr/lib64/libvulkan.so.1 /usr/lib64/libvulkan.so.1.4.309')
    cmds.append('rm /usr/lib64/libvulkan.so')
    cmds.append('symlink /usr/lib64/libvulkan.so /usr/lib64/libvulkan.so.1')
    cmds.append('rm /usr/lib64/dri/msm_dri.so')
    cmds.append('mkdir /usr/lib64/dri')
    cmds.append('symlink /usr/lib64/dri/msm_dri.so ../libgallium-25.0.7.so')
    cmds.append('rm /usr/lib64/dri/freedreno_dri.so')
    cmds.append('symlink /usr/lib64/dri/freedreno_dri.so ../libgallium-25.0.7.so')
    debugfs(cmds, root_img, 'rootfs-debugfs.log')
    run(['e2fsck', '-fy', root_img], timeout=900, log=OUT/'fsck-after.log')

    state_img = OUT/'state.ext4'
    with state_img.open('wb') as f:
        f.truncate(STATE_SECTORS * SECTOR)
    run(['mke2fs', '-q', '-F', '-t', 'ext4', '-b', '4096', '-m', '0', '-L', 'STATE',
         '-U', '51e16ca9-d5ab-4574-b0c7-1827ec021e86',
         '-E', 'root_owner=0:0,lazy_itable_init=0,lazy_journal_init=0', state_img])

    disk_img = OUT/'ram-fydeos-gpt.raw'
    with disk_img.open('wb') as f:
        f.truncate(TOTAL_SECTORS * SECTOR)
    sfdisk_script = f'label: gpt\nunit: sectors\n\n/dev/x: start={STATE_START}, size={STATE_SECTORS}, type=0FC63DAF-8483-4772-8E79-3D69D8477DE4, name=STATE\n/dev/x: start={ROOT_START}, size={ROOT_SECTORS}, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name=linux\n'
    part = Path('/dev/sdb')
    sfdisk_data = sfdisk_script.replace('/dev/x', '/dev/x')
    p = subprocess.run(['sfdisk', '-q', str(disk_img)], input=sfdisk_data, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    if p.returncode != 0:
        raise RuntimeError('sfdisk failed: ' + p.stdout)
    p2 = subprocess.run(['sfdisk', '--partno', '--json', str(disk_img)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
    sgdisk_out = run(['sfdisk', '--part-type', disk_img, '36', 'C12A7328-F81F-11D2-BA4B-00A0C93EC93B'], timeout=60) if False else ''
    run(['dd', f'if={root_img}', f'of={disk_img}', 'bs=512', f'seek={ROOT_START}', 'conv=notrunc,sparse', 'status=none'], timeout=1800)
    run(['dd', f'if={state_img}', f'of={disk_img}', 'bs=512', f'seek={STATE_START}', 'conv=notrunc,sparse', 'status=none'], timeout=600)
    print('GPT raw bytes', TOTAL_SECTORS * SECTOR, 'path', disk_img, flush=True)
    print(run(['sfdisk', '-l', disk_img]), flush=True)


if __name__ == '__main__':
    main()
