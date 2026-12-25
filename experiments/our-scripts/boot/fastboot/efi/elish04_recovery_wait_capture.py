import datetime as dt
import hashlib
import json
import re
import subprocess as sp
import sys
import time
from pathlib import Path


SERIAL = 'YOUR_SERIAL'
FB = '/mnt/d/Apps/platform-tools/fastboot.exe'
ADB = '/mnt/d/Apps/platform-tools/adb.exe'
IMG = Path('/mnt/d/YeisuQwQ/Downloads/elish.img')
IMG_WIN = r'recovery.img'
IMG_SHA = '9222c57e1c2250def7f4dfd1ebc232cd08de4c6550c5dcf2b9e5d0c4141b251f'
BASE = Path('/mnt/e/AI2/tmp')
WAIT_SECONDS = 1200


def now():
    return dt.datetime.now().astimezone().isoformat()


def run(argv, timeout=20):
    try:
        p = sp.run(argv, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=timeout)
        return {'exit': p.returncode, 'timeout': False, 'output': p.stdout}
    except sp.TimeoutExpired as e:
        return {'exit': None, 'timeout': True, 'output': e.stdout or b''}


def text(result):
    return result['output'].decode('utf-8', 'replace')


def ensure(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def main():
    ensure(IMG.is_file() and hashlib.sha256(IMG.read_bytes()).hexdigest() == IMG_SHA, 'recovery image mismatch')
    out = BASE/('elish-r150-recovery-builtin-'+dt.datetime.now().strftime('%Y%m%d-%H%M%S'))
    out.mkdir(mode=0o755)
    record = {'started': now(), 'scope': 'wait for Fastboot then temporary OrangeFox pstore capture',
              'serial': SERIAL, 'image': IMG_WIN, 'image_sha256': IMG_SHA, 'boot_sent': False,
              'flash': False, 'slot_change': False, 'pstore_cleared': False, 'files': {}}
    print('EVIDENCE', out, flush=True)

    def save():
        (out/'capture.json').write_text(json.dumps(record, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')

    try:
        deadline = time.monotonic()+WAIT_SECONDS
        found = False
        while time.monotonic() < deadline:
            d = run([FB, 'devices', '-l'], 10)
            if d['exit'] == 0 and re.search(r'^'+SERIAL+r'\s+fastboot(?:\s|$)', text(d), re.M):
                found = True
                break
            time.sleep(3)
        ensure(found, 'Fastboot device did not appear within wait window')
        (out/'fastboot-before.log').write_bytes(d['output'])
        for key, want in [('product', 'elish'), ('current-slot', 'a')]:
            r = run([FB, '-s', SERIAL, 'getvar', key], 10)
            (out/(key+'-before.log')).write_bytes(r['output'])
            ensure(r['exit'] == 0 and re.search(r'^'+re.escape(key)+r':\s*'+re.escape(want)+r'\b', text(r), re.M), 'unexpected '+key)
        record['boot_started'] = now()
        b = run([FB, '-s', SERIAL, 'boot', IMG_WIN], 60)
        (out/'temporary-boot.log').write_bytes(b['output'])
        record['fastboot_boot'] = {'exit': b['exit'], 'timeout': b['timeout'], 'output': text(b)}
        record['boot_sent'] = ('Sending' in text(b) and 'Booting' in text(b))
        print('BOOT', text(b).strip(), flush=True)
        save()
        ensure(b['exit'] == 0 and not b['timeout'], 'fastboot boot failed; not retrying')
        ad = None
        deadline = time.monotonic()+75
        while time.monotonic() < deadline:
            a = run([ADB, 'devices', '-l'], 8)
            if re.search(r'^'+SERIAL+r'\s+recovery(?:\s|$)', text(a), re.M):
                ad = a
                break
            time.sleep(1)
        ensure(ad is not None, 'OrangeFox did not appear over ADB; not retrying')
        (out/'adb-devices.log').write_bytes(ad['output'])
        for key in ['ro.product.device', 'ro.orangefox.version', 'ro.boot.slot_suffix']:
            r = run([ADB, '-s', SERIAL, 'shell', 'getprop', key], 10)
            record.setdefault('properties', {})[key] = text(r).strip()
        ensure(record['properties'].get('ro.product.device') == 'elish', 'unexpected ADB device')
        listing = run([ADB, '-s', SERIAL, 'shell', 'ls -l /sys/fs/pstore'], 10)
        (out/'pstore-list.txt').write_bytes(listing['output'])
        names = []
        for line in text(listing).splitlines():
            m = re.search(r'(\S+)$', line.strip())
            if m and ('ramoops' in m.group(1) or m.group(1).startswith(('console-', 'dmesg-'))):
                names.append(m.group(1))
        for name in sorted(set(names)):
            r = run([ADB, '-s', SERIAL, 'exec-out', 'cat', '/sys/fs/pstore/'+name], 30)
            ensure(r['exit'] == 0 and not r['timeout'], 'failed to read '+name)
            path = out/name
            path.write_bytes(r['output'])
            record['files'][name] = {'bytes': len(r['output']), 'sha256': hashlib.sha256(r['output']).hexdigest()}
            if 'console-ramoops' in name:
                decoded = r['output'].decode('utf-8', 'replace')
                if len(r['output']) <= 65536 and decoded.strip():
                    print('FULL CONSOLE RAMOOPS BEGIN', flush=True)
                    print(decoded[:60000], flush=True)
                    print('FULL CONSOLE RAMOOPS END', flush=True)
                hits = [line for line in decoded.splitlines() if any(k in line for k in ('ELISH04', 'E04 ', 'Linux version', 'Kernel panic', 'Machine model', 'ramoops: using', 'using embedded CSOT DTB'))]
                (out/'console-hits.txt').write_text('\n'.join(hits)+'\n', encoding='utf-8')
                record['console_hits'] = hits[-80:]
                for line in hits[-30:]:
                    print(line, flush=True)
        save()
    except Exception as e:
        record['error'] = str(e)
        print('ERROR', str(e), file=sys.stderr, flush=True)
    finally:
        a = run([ADB, '-s', SERIAL, 'get-state'], 8)
        if a['exit'] == 0 and text(a).strip() == 'recovery':
            r = run([ADB, '-s', SERIAL, 'reboot', 'bootloader'], 15)
            record['return_command'] = {'exit': r['exit'], 'timeout': r['timeout'], 'output': text(r)}
        deadline = time.monotonic()+35
        final = None
        while time.monotonic() < deadline:
            f = run([FB, 'devices', '-l'], 8)
            if re.search(r'^'+SERIAL+r'\s+fastboot(?:\s|$)', text(f), re.M):
                final = f
                break
            time.sleep(1)
        if final:
            (out/'fastboot-after.log').write_bytes(final['output'])
            record['final_fastboot'] = True
            for key in ('product', 'current-slot'):
                r = run([FB, '-s', SERIAL, 'getvar', key], 10)
                record.setdefault('final', {})[key] = text(r).strip().splitlines()[0] if text(r).strip() else ''
            print('FINAL', record.get('final'), flush=True)
        else:
            record['final_fastboot'] = False
        record['finished'] = now()
        save()
        print('CAPTURE', out/'capture.json', flush=True)


if __name__ == '__main__':
    main()
