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
    while [ ! -e /var/log/ui/ui.LATEST ]; do sleep 2; done
    while true; do
        echo "ELISH_CHROME_DEBUG time=$(date +%s)"
        echo "ELISH_CHROME_DEBUG fatals"
        grep -n -E 'FATAL|Check failed|CHECK failed|Trace/breakpoint|SIGABRT|SIGTRAP|DCHECK|Fatal|Could not find SharedImage|Renderer crash' /var/log/ui/ui.LATEST 2>/dev/null | grep -v 'chrome_crashpad_handler' | tail -n 8 || true
        echo "ELISH_CHROME_DEBUG tail"
        grep -v 'chrome_crashpad_handler' /var/log/ui/ui.LATEST 2>/dev/null | tail -n 20 || true
        echo "ELISH_CHROME_DEBUG procs"
        ps -ef 2>/dev/null | grep '/opt/google/chrome/chrome ' | grep -v grep | grep -v crashpad | cut -c1-160 || true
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
    conf = subprocess.run(['debugfs', '-R', 'cat /etc/chrome_dev.conf', str(root)], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True, check=True).stdout
    drop = ('--v=1', '--enable-hardware-overlays=single-fullscreen', '--enable-zero-copy',
            '--drm-virtual-connector-is-external', '--disable-gpu', '--use-gl=angle', '--use-angle=swiftshader')
    lines = [line for line in conf.splitlines() if line.strip() not in drop]
    lines += ['--disable-gpu', '--use-gl=angle', '--use-angle=swiftshader']
    conf_file = work / 'chrome_dev.conf'
    conf_file.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    job = work / 'elish-chrome-debug7.conf'
    job.write_text(DEBUG_JOB, encoding='utf-8')
    commands = ['rm /etc/chrome_dev.conf', f'write {conf_file} /etc/chrome_dev.conf',
                'set_inode_field /etc/chrome_dev.conf mode 0100644',
                'set_inode_field /etc/chrome_dev.conf uid 0', 'set_inode_field /etc/chrome_dev.conf gid 0',
                'rm /etc/init/elish-chrome-debug.conf',
                f'write {job} /etc/init/elish-chrome-debug.conf',
                'set_inode_field /etc/init/elish-chrome-debug.conf mode 0100644',
                'set_inode_field /etc/init/elish-chrome-debug.conf uid 0',
                'set_inode_field /etc/init/elish-chrome-debug.conf gid 0']
    script = work / 'nogpu-debugfs.txt'
    script.write_text('\n'.join(commands) + '\n', encoding='utf-8')
    output = lab.run(['debugfs', '-w', '-f', script, root], work / 'nogpu-debugfs.log', timeout=300)
    lab.require('File not found' not in output and 'No such file' not in output, output[-2000:])
    lab.run(['e2fsck', '-fn', root], work / 'root-fsck7.log', timeout=600)
    root_sha = lab.digest(root)
    disk = work / 'layout-state/lab-only.raw'
    lab.file_check(disk)
    lab.run(['dd', f'if={root}', f'of={disk}', 'bs=1M', 'seek=1', 'conv=notrunc,fsync', 'status=none'], timeout=600)
    lab.require(lab.digest(disk, 1024**2, root.stat().st_size) == root_sha, 'No-GPU disk readback mismatch')
    for index in range(1, 30):
        if not (work / f'frames-run{index}').exists() and not (work / f'serial-run{index}.log').exists():
            for old, new in (('frames', f'frames-run{index}'), ('serial-cortex-a76.log', f'serial-run{index}.log'),
                             ('result.json', f'result-run{index}.json'), ('qemu.log', f'qemu-run{index}.log')):
                source = work / old
                target = work / new
                if source.exists() and not target.exists():
                    source.rename(target)
            break
    result = chrome_lab.boot_display(work, disk, chrome_lab.KERNEL, 900, smp=4, memory=4096,
                                     shot_interval=6, cpu='max')
    (work / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result['evidence'], ensure_ascii=False), flush=True)
    print(f'Frames: {len(result["frames"])}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
