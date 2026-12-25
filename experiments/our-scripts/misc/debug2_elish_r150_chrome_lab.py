import json
import subprocess
import tempfile
from pathlib import Path

import elish_stateful_lab as lab
import boot_elish_r150_chrome_lab as chrome_lab


BASE_WORK = lab.LAB / 'ab-chrome-okmu2rx4'
OUT = chrome_lab.OUT
DEBUG_JOB = '''start on started ui
task
script
    exec > /dev/console 2>&1
    while true; do
        echo "ELISH_CHROME_DEBUG time=$(date +%s)"
        ps -ef 2>&1 | grep -E 'chrome|session_manager' | grep -v grep
        echo "ELISH_CHROME_DEBUG errors"
        grep -n -E 'FATAL|Check failed|CHECK failed|Trace/breakpoint|SIGABRT|SIGTRAP|ERROR chrome|eglInitialize|GLDisplay|Ozone|ozone|gbm|GBM|SwiftShader|swiftshader|Vulkan|vulkan' /var/log/chrome/chrome 2>&1 | tail -n 30
        echo "ELISH_CHROME_DEBUG tail"
        tail -n 30 /var/log/chrome/chrome 2>&1
        sleep 15
    done
end script
'''


def main():
    lab.require(lab.run(['findmnt', '-n', '-o', 'UUID', '--mountpoint', chrome_lab.SDK]).strip() ==
                '8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2', 'Expected the E-drive build volume')
    chrome_lab.verify_kernel()
    work = Path(tempfile.mkdtemp(prefix='ab-chrome-swift-', dir=lab.LAB))
    print(f'Chrome SwiftShader lab directory: {work}', flush=True)
    root = work / 'instrumented-rootfs.img'
    lab.run(['cp', '--reflink=auto', '--sparse=always', '--', BASE_WORK / 'instrumented-rootfs.img', root], timeout=600)
    conf = subprocess.run(['debugfs', '-R', 'cat /etc/chrome_dev.conf', str(root)], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True, check=True).stdout
    conf += '\n--use-gl=angle\n--use-angle=swiftshader\n--enable-logging=stderr\n'
    conf_file = work / 'chrome_dev.conf'
    conf_file.write_text(conf, encoding='utf-8')
    job = work / 'elish-chrome-debug.conf'
    job.write_text(DEBUG_JOB, encoding='utf-8')
    commands = [f'rm /etc/chrome_dev.conf', f'write {conf_file} /etc/chrome_dev.conf',
                'set_inode_field /etc/chrome_dev.conf mode 0100644',
                'set_inode_field /etc/chrome_dev.conf uid 0', 'set_inode_field /etc/chrome_dev.conf gid 0',
                f'write {job} /etc/init/elish-chrome-debug.conf',
                'set_inode_field /etc/init/elish-chrome-debug.conf mode 0100644',
                'set_inode_field /etc/init/elish-chrome-debug.conf uid 0',
                'set_inode_field /etc/init/elish-chrome-debug.conf gid 0']
    checks = []
    for name, mode in (('libvk_swiftshader.so', '0100755'), ('libvulkan.so.1', '0100755'),
                       ('vk_swiftshader_icd.json', '0100644')):
        source = OUT / name
        lab.file_check(source)
        dest = f'/opt/google/chrome/{name}'
        if chrome_lab.debugfs_exists(root, dest):
            commands.append(f'rm {dest}')
        commands.append(f'write {source} {dest}')
        commands += [f'set_inode_field {dest} uid 0', f'set_inode_field {dest} gid 0',
                     f'set_inode_field {dest} mode {mode}']
        checks.append((dest, source))
    script = work / 'swift-debugfs.txt'
    script.write_text('\n'.join(commands) + '\n', encoding='utf-8')
    output = lab.run(['debugfs', '-w', '-f', script, root], work / 'swift-debugfs.log', timeout=600)
    lab.require('File not found' not in output and 'No such file' not in output, output[-2000:])
    for dest, source in checks:
        extracted = work / ('readback-' + dest.replace('/', '_'))
        lab.run(['debugfs', '-R', f'dump {dest} {extracted}', root], timeout=300)
        lab.require(lab.digest(extracted) == lab.digest(source), f'Readback mismatch: {dest}')
    lab.run(['e2fsck', '-fn', root], work / 'root-fsck.log', timeout=600)
    root_sha = lab.digest(root)
    folder = work / 'layout-state'
    folder.mkdir()
    disk = folder / 'lab-only.raw'
    lab.run(['cp', '--reflink=auto', '--sparse=always', '--', BASE_WORK / 'layout-state/lab-only.raw', disk], timeout=600)
    lab.file_check(disk)
    lab.require(disk.stat().st_size == lab.DISK_BYTES and disk.stat().st_nlink == 1, 'Bad SwiftShader disk copy')
    lab.run(['dd', f'if={root}', f'of={disk}', 'bs=1M', 'seek=1', 'conv=notrunc,fsync', 'status=none'], timeout=600)
    lab.require(lab.digest(disk, 1024**2, root.stat().st_size) == root_sha, 'SwiftShader disk readback mismatch')
    result = chrome_lab.boot_display(work, disk, chrome_lab.KERNEL, 600)
    (work / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result['evidence'], ensure_ascii=False), flush=True)
    print(f'Frames: {len(result["frames"])}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
