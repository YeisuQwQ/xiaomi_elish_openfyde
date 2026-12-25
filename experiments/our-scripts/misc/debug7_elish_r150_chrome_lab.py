import json
from pathlib import Path

import elish_stateful_lab as lab
import boot_elish_r150_chrome_lab as chrome_lab


WORK = lab.LAB / 'ab-chrome-verbose-6k7w954_'
DEBUG_JOB = '''start on started ui
task
script
    exec > /dev/console 2>&1
    printed=0
    while [ ! -e /var/log/chrome/chrome ]; do sleep 2; done
    while true; do
        echo "ELISH_CHROME_DEBUG time=$(date +%s)"
        if [ "$printed" = 0 ] && grep -q 'chrome_crashpad_handler' /var/log/chrome/chrome 2>/dev/null; then
            echo "ELISH_CHROME_DEBUG filtered-tail"
            grep -v 'chrome_crashpad_handler' /var/log/ui/ui.LATEST 2>&1 | tail -n 160 || true
            echo "ELISH_CHROME_DEBUG fatal-grep"
            grep -n -E 'FATAL|Check failed|CHECK failed|Trace/breakpoint|SIGABRT|SIGTRAP|DCHECK|Fatal|ERROR|WARNING' /var/log/ui/ui.LATEST 2>&1 | grep -v 'chrome_crashpad_handler' | tail -n 60 || true
            echo "ELISH_CHROME_DEBUG end-context"
            printed=1
        fi
        sleep 10
    done
end script
'''


def main():
    lab.require(lab.run(['findmnt', '-n', '-o', 'UUID', '--mountpoint', chrome_lab.SDK]).strip() ==
                '8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2', 'Expected the E-drive build volume')
    chrome_lab.verify_kernel()
    work = WORK
    root = work / 'instrumented-rootfs.img'
    job = work / 'elish-chrome-debug4.conf'
    job.write_text(DEBUG_JOB, encoding='utf-8')
    commands = ['rm /etc/init/elish-chrome-debug.conf',
                f'write {job} /etc/init/elish-chrome-debug.conf',
                'set_inode_field /etc/init/elish-chrome-debug.conf mode 0100644',
                'set_inode_field /etc/init/elish-chrome-debug.conf uid 0',
                'set_inode_field /etc/init/elish-chrome-debug.conf gid 0']
    script = work / 'diag4-debugfs.txt'
    script.write_text('\n'.join(commands) + '\n', encoding='utf-8')
    output = lab.run(['debugfs', '-w', '-f', script, root], work / 'diag4-debugfs.log', timeout=300)
    lab.require('File not found' not in output and 'No such file' not in output, output[-2000:])
    lab.run(['e2fsck', '-fn', root], work / 'root-fsck4.log', timeout=600)
    root_sha = lab.digest(root)
    disk = work / 'layout-state/lab-only.raw'
    lab.file_check(disk)
    lab.run(['dd', f'if={root}', f'of={disk}', 'bs=1M', 'seek=1', 'conv=notrunc,fsync', 'status=none'], timeout=600)
    lab.require(lab.digest(disk, 1024**2, root.stat().st_size) == root_sha, 'Diagnostics4 disk readback mismatch')
    for old, new in (('frames', 'frames-run3'), ('serial-cortex-a76.log', 'serial-run3.log'),
                     ('result.json', 'result-run3.json'), ('qemu.log', 'qemu-run3.log')):
        source = work / old
        target = work / new
        if source.exists() and not target.exists():
            source.rename(target)
    result = chrome_lab.boot_display(work, disk, chrome_lab.KERNEL, 600, smp=4, memory=4096, shot_interval=6)
    (work / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result['evidence'], ensure_ascii=False), flush=True)
    print(f'Frames: {len(result["frames"])}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
