import json
from pathlib import Path

import elish_stateful_lab as lab
import boot_elish_r150_chrome_lab as chrome_lab


WORK = lab.LAB / 'ab-chrome-verbose-6k7w954_'
DEBUG_JOB = '''start on started ui
task
script
    exec > /dev/console 2>&1
    while [ ! -e /var/log/ui/ui.LATEST ]; do sleep 2; done
    while true; do
        echo "ELISH_CHROME_DEBUG time=$(date +%s)"
        echo "ELISH_CHROME_DEBUG tail"
        grep -v 'chrome_crashpad_handler' /var/log/ui/ui.LATEST 2>/dev/null | tail -n 25 || true
        echo "ELISH_CHROME_DEBUG fatals"
        grep -n -E 'FATAL|Check failed|CHECK failed|Trace/breakpoint|SIGABRT|SIGTRAP|DCHECK|Fatal' /var/log/ui/ui.LATEST 2>/dev/null | tail -n 8 || true
        echo "ELISH_CHROME_DEBUG procs"
        ps -ef 2>/dev/null | grep '/opt/google/chrome/chrome ' | grep -v grep | grep -v crashpad | cut -c1-200 || true
        sleep 25
    done
end script
'''


def main():
    lab.require(lab.run(['findmnt', '-n', '-o', 'UUID', '--mountpoint', chrome_lab.SDK]).strip() ==
                '8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2', 'Expected the E-drive build volume')
    chrome_lab.verify_kernel()
    work = WORK
    root = work / 'instrumented-rootfs.img'
    job = work / 'elish-chrome-debug5.conf'
    job.write_text(DEBUG_JOB, encoding='utf-8')
    commands = ['rm /etc/init/elish-chrome-debug.conf',
                f'write {job} /etc/init/elish-chrome-debug.conf',
                'set_inode_field /etc/init/elish-chrome-debug.conf mode 0100644',
                'set_inode_field /etc/init/elish-chrome-debug.conf uid 0',
                'set_inode_field /etc/init/elish-chrome-debug.conf gid 0']
    script = work / 'diag5-debugfs.txt'
    script.write_text('\n'.join(commands) + '\n', encoding='utf-8')
    output = lab.run(['debugfs', '-w', '-f', script, root], work / 'diag5-debugfs.log', timeout=300)
    lab.require('File not found' not in output and 'No such file' not in output, output[-2000:])
    lab.run(['e2fsck', '-fn', root], work / 'root-fsck5.log', timeout=600)
    root_sha = lab.digest(root)
    disk = work / 'layout-state/lab-only.raw'
    lab.file_check(disk)
    lab.run(['dd', f'if={root}', f'of={disk}', 'bs=1M', 'seek=1', 'conv=notrunc,fsync', 'status=none'], timeout=600)
    lab.require(lab.digest(disk, 1024**2, root.stat().st_size) == root_sha, 'Diagnostics5 disk readback mismatch')
    for old, new in (('frames', 'frames-run4'), ('serial-cortex-a76.log', 'serial-run4.log'),
                     ('result.json', 'result-run4.json'), ('qemu.log', 'qemu-run4.log')):
        source = work / old
        target = work / new
        if source.exists() and not target.exists():
            source.rename(target)
    result = chrome_lab.boot_display(work, disk, chrome_lab.KERNEL, 900, smp=4, memory=4096, shot_interval=8)
    (work / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result['evidence'], ensure_ascii=False), flush=True)
    print(f'Frames: {len(result["frames"])}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
