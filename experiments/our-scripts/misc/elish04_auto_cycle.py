import json
import subprocess as sp
import sys
import time
from pathlib import Path

FB = '/mnt/d/Apps/platform-tools/fastboot.exe'
ADB = '/mnt/d/Apps/platform-tools/adb.exe'
OF_IMG = r'recovery.img'
SERIAL = 'YOUR_SERIAL'


def run(a, timeout=30):
    try:
        p = sp.run(a, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.PIPE, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).decode('utf-8', 'replace'), p.stdout
    except sp.TimeoutExpired as e:
        return -1, '', e.stdout or b''


def wait_fastboot(sec):
    end = time.time() + sec
    while time.time() < end:
        r, o, _ = run([FB, 'devices', '-l'], 8)
        if SERIAL in o and 'fastboot' in o:
            return True
        time.sleep(2)
    return False


def main():
    img = sys.argv[1]
    if img.startswith('/mnt/') and len(img) > 6 and img[5].isalpha() and img[6] == '/':
        img = img[5].upper() + ':\\' + img[7:].replace('/', '\\')
    out_dir = Path(sys.argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)
    if not wait_fastboot(60):
        print('ABORT: not in fastboot', flush=True)
        return 2
    t0 = time.time()
    r, o, _ = run([FB, '-s', SERIAL, 'boot', img], 60)
    print('BOOT', r, o.strip().replace('\n', ' | '), flush=True)
    if r != 0:
        return 3
    returned = wait_fastboot(120)
    print('RETURNED_TO_FASTBOOT', returned, 'after_s', int(time.time() - t0), flush=True)
    if not returned:
        print('NOT RETURNED; leaving device untouched', flush=True)
        (out_dir/'summary.json').write_text(json.dumps({'returned_to_fastboot': False, 'elapsed': int(time.time()-t0)})+'\n')
        return 4
    r, o, _ = run([FB, '-s', SERIAL, 'boot', OF_IMG], 60)
    print('OF_BOOT', r, o.strip().replace('\n', ' | '), flush=True)
    ad = False
    end = time.time() + 75
    while time.time() < end:
        time.sleep(1.5)
        r, o, _ = run([ADB, 'devices', '-l'], 8)
        if 'recovery' in o and SERIAL in o:
            ad = True
            break
    if not ad:
        print('NO RECOVERY ADB', flush=True)
        return 5
    r, listing, _ = run([ADB, '-s', SERIAL, 'shell', 'ls', '/sys/fs/pstore'], 15)
    names = [x.strip() for x in listing.split() if x.strip()]
    (out_dir/'pstore-list.txt').write_text(listing)
    print('PSTORE LIST', names, flush=True)
    for name in names:
        if not name.endswith('.txt') and '/' not in name:
            r, _, raw = run([ADB, '-s', SERIAL, 'exec-out', 'cat', '/sys/fs/pstore/' + name], 30)
            (out_dir/name).write_bytes(raw)
            print('GOT', name, len(raw), flush=True)
    run([ADB, '-s', SERIAL, 'reboot', 'bootloader'], 15)
    final = wait_fastboot(40)
    (out_dir/'summary.json').write_text(json.dumps({'returned_to_fastboot': True, 'final_fastboot': final})+'\n')
    print('FINAL_FASTBOOT', final, flush=True)
    s = (out_dir/'console-ramoops-0').read_bytes().decode('latin-1', 'replace')
    print('=== REPORT ===')
    print(s)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
