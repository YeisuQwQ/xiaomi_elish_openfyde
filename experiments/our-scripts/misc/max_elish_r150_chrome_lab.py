import json
import subprocess
from pathlib import Path

import elish_stateful_lab as lab
import boot_elish_r150_chrome_lab as chrome_lab


WORK = lab.LAB / 'ab-chrome-verbose-6k7w954_'
DEBUG_JOB = '''start on started ui
task
script
    exec > /dev/console 2>&1
    while true; do
        echo "ELISH_MAX time=$(date +%s)"
        grep -v 'chrome_crashpad_handler' /var/log/ui/ui.LATEST 2>/dev/null | tail -n 10 || true
        sleep 30
    done
end script
'''


def main():
    lab.require(lab.run(['findmnt', '-n', '-o', 'UUID', '--mountpoint', chrome_lab.SDK]).strip() ==
                '8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2', 'Expected the E-drive build volume')
    chrome_lab.verify_kernel()
    work = WORK
    root = work / 'instrumented-rootfs.img'
    conf = subprocess.run(['debugfs', '-R', 'cat /etc/chrome_dev.conf', str(root)], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True, check=True).stdout
    conf = '\n'.join(line for line in conf.splitlines() if line.strip() != '--v=1') + '\n'
    conf_file = work / 'chrome_dev.conf'
    conf_file.write_text(conf, encoding='utf-8')
    job = work / 'elish-chrome-debug6.conf'
    job.write_text(DEBUG_JOB, encoding='utf-8')
    commands = ['rm /etc/chrome_dev.conf', f'write {conf_file} /etc/chrome_dev.conf',
                'set_inode_field /etc/chrome_dev.conf mode 0100644',
                'set_inode_field /etc/chrome_dev.conf uid 0', 'set_inode_field /etc/chrome_dev.conf gid 0',
                'rm /etc/init/elish-chrome-debug.conf',
                f'write {job} /etc/init/elish-chrome-debug.conf',
                'set_inode_field /etc/init/elish-chrome-debug.conf mode 0100644',
                'set_inode_field /etc/init/elish-chrome-debug.conf uid 0',
                'set_inode_field /etc/init/elish-chrome-debug.conf gid 0']
    script = work / 'max-debugfs.txt'
    script.write_text('\n'.join(commands) + '\n', encoding='utf-8')
    output = lab.run(['debugfs', '-w', '-f', script, root], work / 'max-debugfs.log', timeout=300)
    lab.require('File not found' not in output and 'No such file' not in output, output[-2000:])
    lab.run(['e2fsck', '-fn', root], work / 'root-fsck6.log', timeout=600)
    root_sha = lab.digest(root)
    disk = work / 'layout-state/lab-only.raw'
    lab.file_check(disk)
    lab.run(['dd', f'if={root}', f'of={disk}', 'bs=1M', 'seek=1', 'conv=notrunc,fsync', 'status=none'], timeout=600)
    lab.require(lab.digest(disk, 1024**2, root.stat().st_size) == root_sha, 'Max disk readback mismatch')
    for old, new in (('frames', 'frames-run5'), ('serial-cortex-a76.log', 'serial-run5.log'),
                     ('result.json', 'result-run5.json'), ('qemu.log', 'qemu-run5.log')):
        source = work / old
        target = work / new
        if source.exists() and not target.exists():
            source.rename(target)
    result = chrome_lab.boot_display(work, disk, chrome_lab.KERNEL, 900, smp=4, memory=4096,
                                     shot_interval=6, cpu='max')
    (work / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result['evidence'], ensure_ascii=False), flush=True)
    print(f'Frames: {len(result["frames"])}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
