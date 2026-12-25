import json
import shutil
import tempfile
from pathlib import Path

import elish_stateful_lab as lab
import boot_elish_r150_chrome_lab as chrome_lab


BASE_WORK = lab.LAB / 'ab-chrome-swift-ysoew2j1'
DEBUG_JOB = '''start on started ui
task
script
    exec > /dev/console 2>&1
    while [ ! -e /var/log/chrome/chrome ]; do sleep 2; done
    while true; do
        echo "ELISH_CHROME_DEBUG time=$(date +%s)"
        echo "ELISH_CHROME_DEBUG procs"
        ps -ef 2>&1 | grep -E 'chrome|session_manager' | grep -v grep || true
        echo "ELISH_CHROME_DEBUG errors"
        grep -n -E 'FATAL|Check failed|CHECK failed|Trace/breakpoint|SIGABRT|SIGTRAP|ERROR|WARNING|eglInitialize|GLDisplay|Ozone|ozone|gbm|GBM|SwiftShader|swiftshader|Vulkan|vulkan|GLES|EGL|Failed' /var/log/chrome/chrome 2>&1 | tail -n 40 || true
        echo "ELISH_CHROME_DEBUG tail"
        tail -n 30 /var/log/chrome/chrome 2>&1 || true
        sleep 15
    done
end script
'''


def main():
    lab.require(lab.run(['findmnt', '-n', '-o', 'UUID', '--mountpoint', chrome_lab.SDK]).strip() ==
                '8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2', 'Expected the E-drive build volume')
    chrome_lab.verify_kernel()
    work = Path(tempfile.mkdtemp(prefix='ab-chrome-diag-', dir=lab.LAB))
    print(f'Chrome diagnostics directory: {work}', flush=True)
    root = work / 'instrumented-rootfs.img'
    lab.run(['cp', '--reflink=auto', '--sparse=always', '--', BASE_WORK / 'instrumented-rootfs.img', root], timeout=600)
    job = work / 'elish-chrome-debug.conf'
    job.write_text(DEBUG_JOB, encoding='utf-8')
    commands = [f'rm /etc/init/elish-chrome-debug.conf',
                f'write {job} /etc/init/elish-chrome-debug.conf',
                'set_inode_field /etc/init/elish-chrome-debug.conf mode 0100644',
                'set_inode_field /etc/init/elish-chrome-debug.conf uid 0',
                'set_inode_field /etc/init/elish-chrome-debug.conf gid 0']
    script = work / 'diag-debugfs.txt'
    script.write_text('\n'.join(commands) + '\n', encoding='utf-8')
    output = lab.run(['debugfs', '-w', '-f', script, root], work / 'diag-debugfs.log', timeout=300)
    lab.require('File not found' not in output and 'No such file' not in output, output[-2000:])
    lab.run(['e2fsck', '-fn', root], work / 'root-fsck.log', timeout=600)
    root_sha = lab.digest(root)
    folder = work / 'layout-state'
    folder.mkdir()
    disk = folder / 'lab-only.raw'
    lab.run(['cp', '--reflink=auto', '--sparse=always', '--', BASE_WORK / 'layout-state/lab-only.raw', disk], timeout=600)
    lab.file_check(disk)
    lab.require(disk.stat().st_size == lab.DISK_BYTES and disk.stat().st_nlink == 1, 'Bad diagnostics disk copy')
    lab.run(['dd', f'if={root}', f'of={disk}', 'bs=1M', 'seek=1', 'conv=notrunc,fsync', 'status=none'], timeout=600)
    lab.require(lab.digest(disk, 1024**2, root.stat().st_size) == root_sha, 'Diagnostics disk readback mismatch')
    result = chrome_lab.boot_display(work, disk, chrome_lab.KERNEL, 420)
    (work / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result['evidence'], ensure_ascii=False), flush=True)
    print(f'Frames: {len(result["frames"])}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
