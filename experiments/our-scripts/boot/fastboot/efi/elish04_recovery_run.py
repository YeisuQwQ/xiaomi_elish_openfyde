import argparse
import datetime as dt
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path


BASE = Path('/mnt/e/AI2/tmp/elish-r150-cable')
FIXTURE = BASE/'ram-probe-tp6kgv1r'
ADB = '/mnt/d/Apps/platform-tools/adb.exe'
SERIAL = 'YOUR_SERIAL'
PAYLOAD = ('elish04-recovery-payload.tar.gz', 135903321, '992ccb2c3a62f245e5e41b338c2d56f001bacb2c39a1b1dad19fa10b8d278011')
PROBE = ('elish04-recovery-probe', 597936, 'fae5c0e37639ea651f18e45e757dd54ea77f47b9216047158fabe81f55d4b98f')
EXPECTED = {
    'ELISH04-REC isolated RAM tree; uid=1000; socket denied; no graphical session',
    'Chromium 150.0.7871.208',
    'ELISH04-REC EXIT probe=chrome-version status=0 signal=0 timed=0',
    'immediate-load=12/12',
    'ELISH04-REC EXIT probe=libraries status=0 signal=0 timed=0',
    'ELISH04-REC DONE status=0',
}


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def command(*args, seconds=12):
    return subprocess.run([ADB, '-s', SERIAL, *args], stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=seconds)


def result(p):
    return {'returncode': p.returncode, 'stdout': p.stdout.decode('utf-8', 'replace'),
            'stderr': p.stderr.decode('utf-8', 'replace')}


def checked(*args, seconds=12):
    p = command(*args, seconds=seconds)
    require(p.returncode == 0, f'{args[0]} failed ({p.returncode}): {result(p)["stderr"].strip()[:500]}')
    return p.stdout.decode('utf-8', 'replace').strip()


def preflight(check_space=False):
    require(checked('get-state') == 'recovery', 'ADB is not Recovery')
    values = {}
    for key, expected in [('ro.product.device', 'elish'), ('ro.orangefox.version', '25.01.18'), ('ro.boot.slot_suffix', '_a')]:
        values[key] = checked('shell', '-T', f'getprop {key}')
        require(values[key] == expected, f'unexpected {key}: {values[key]}')
    require(checked('shell', '-T', 'id -u') == '0', 'expected Recovery root shell')
    values['selinux'] = checked('shell', '-T', 'getenforce')
    require(values['selinux'] == 'Enforcing', 'expected SELinux Enforcing')
    require(checked('shell', '-T', 'readlink -f /tmp') == '/tmp', '/tmp is not canonical')
    lines = checked('exec-out', 'cat', '/proc/self/mountinfo').splitlines()
    match, = [line for line in lines if len(line.split()) > 6 and line.split()[4] == '/tmp']
    lhs, rhs = match.split(' - ', 1)
    require(rhs.split()[0] == 'tmpfs' and 'rw' in lhs.split()[5].split(',') and 'noexec' not in lhs.split()[5].split(','),
            f'/tmp is not executable, writable tmpfs: {match}')
    values['tmp_mount_type'] = 'tmpfs'
    values['kernel'] = checked('exec-out', 'uname', '-r')
    if check_space:
        usage = checked('shell', '-T', 'df -k /tmp').splitlines()[-1].split()
        require(usage[-1] == '/tmp' and int(usage[3]) >= 786432, 'insufficient tmpfs reserve')
        RAM = re.search(r'^MemAvailable:\s+(\d+)\s+kB$', checked('exec-out', 'cat', '/proc/meminfo'), re.M)
        require(RAM is not None and int(RAM[1]) >= 1048576, 'insufficient system memory reserve')
        values['tmp_available_kib'] = int(usage[3])
        values['mem_available_kib'] = int(RAM[1])
    return values


def guard(directory, existing):
    require(re.fullmatch(r'/tmp/elish04-[0-9a-f]{32}', directory) is not None, directory)
    lines = [
        'set -eu',
        f'd={directory}',
        '[ "$(id -u)" = 0 ]',
        '[ "$(readlink -f /tmp)" = /tmp ]',
        'ok=0',
        'while read -r a b c root mountpoint options rest; do',
        '  case "$mountpoint" in',
        '    /tmp)',
        '      case " $rest " in *" - tmpfs "*) ;; *) exit 78 ;; esac',
        '      case ",$options," in *,noexec,*|*,ro,*) exit 78 ;; esac',
        '      ok=1 ;;',
        '    "$d"|"$d"/*) exit 78 ;;',
        '  esac',
        'done </proc/self/mountinfo',
        '[ "$ok" = 1 ]',
    ]
    if existing:
        lines += ['[ -d "$d" ] && [ ! -L "$d" ]', '[ "$(readlink -f "$d")" = "$d" ]', '[ "$(stat -c %u "$d")" = 0 ]']
    else:
        lines += ['[ ! -e "$d" ] && [ ! -L "$d" ]']
    return lines


def script(directory, lines, existing=True, seconds=12):
    return command('shell', '-T', '\n'.join(guard(directory, existing) + lines), seconds=seconds)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--confirmed-recovery-ram-only', action='store_true', required=True)
    parser.parse_args()
    require(os.geteuid() != 0 and BASE.resolve(strict=True) == BASE and FIXTURE.resolve(strict=True) == FIXTURE, 'unexpected workspace')
    for name, length, digest in (PAYLOAD, PROBE):
        path = FIXTURE/name
        require(path.resolve(strict=True) == path and stat.S_ISREG(path.lstat().st_mode), name)
        require(path.stat().st_size == length and sha(path) == digest, f'input mismatch: {name}')
    pre = preflight(True)
    out = Path(tempfile.mkdtemp(prefix='device-ram-probe-', dir=BASE))
    directory = '/tmp/elish04-'+uuid.uuid4().hex
    summary = {'started': dt.datetime.now().astimezone().isoformat(), 'adb_serial': SERIAL, 'scope': 'OrangeFox RAM probe only',
               'preflight': pre, 'temporary_path': directory, 'transfer': {}, 'created': False, 'executed': False,
               'cleanup_verified': False, 'passed': False, 'mainline_or_ash_tested': False}
    print('Local evidence:', out, flush=True)
    failure = None
    try:
        made = script(directory, ['umask 077', 'mkdir -m 0700 -- "$d"'], existing=False)
        summary['create'] = result(made)
        require(made.returncode == 0, 'temporary directory creation refused: '+summary['create']['stderr'][:400])
        summary['created'] = True
        for (name, _, _), remote in ((PAYLOAD, '.payload.tgz'), (PROBE, '.probe')):
            local = subprocess.check_output(['wslpath', '-w', str(FIXTURE/name)], text=True, timeout=5).strip()
            p = command('push', local, f'{directory}/{remote}', seconds=120)
            summary['transfer'][remote] = result(p)
            require(p.returncode == 0, f'{name} transfer failed: {summary["transfer"][remote]["stderr"][:400]}')
            print(f'{name}: transferred to Recovery RAM', flush=True)
        ready = script(directory, [
            '[ -f "$d/.payload.tgz" ] && [ ! -L "$d/.payload.tgz" ]',
            '[ -f "$d/.probe" ] && [ ! -L "$d/.probe" ]',
            f'set -- $(/system/bin/sha256sum "$d/.payload.tgz"); [ "${{1-}}" = {PAYLOAD[2]} ]',
            f'set -- $(/system/bin/sha256sum "$d/.probe"); [ "${{1-}}" = {PROBE[2]} ]',
            'chmod 0600 "$d/.payload.tgz"',
            'chmod 0700 "$d/.probe"',
            '/system/bin/tar -xzf "$d/.payload.tgz" -C "$d"',
            '[ "$(stat -c %a "$d/tmp")" = 1777 ]',
            '[ -x "$d/opt/google/chrome/chrome" ] && [ -x "$d/sbin/elish04-check" ]',
            'chmod 0755 "$d"',
        ], seconds=100)
        summary['prepare'] = result(ready)
        require(ready.returncode == 0, 'RAM unpack or checksum failed: '+summary['prepare']['stderr'][:500])
        preflight()
        summary['executed'] = True
        p = script(directory, ['exec "$d/.probe" "$d"'], seconds=112)
        (out/'probe.stdout.log').write_bytes(p.stdout)
        (out/'probe.stderr.log').write_bytes(p.stderr)
        summary['probe'] = result(p)
        markers = {line.strip() for line in summary['probe']['stdout'].splitlines()}
        summary['passed'] = p.returncode == 0 and EXPECTED <= markers
        print(summary['probe']['stdout'].strip(), flush=True)
        if summary['probe']['stderr'].strip():
            print(summary['probe']['stderr'].strip()[:1400], flush=True)
        require(summary['passed'], f'probe not verified (returncode={p.returncode})')
    except Exception as err:
        failure = str(err)
        summary['error'] = failure
    finally:
        if summary['created']:
            try:
                summary['postflight'] = preflight()
                p = script(directory, ['rm -rf -- "$d"', '[ ! -e "$d" ] && [ ! -L "$d" ]'], seconds=30)
                summary['cleanup'] = result(p)
                summary['cleanup_verified'] = p.returncode == 0
                require(summary['cleanup_verified'], 'RAM cleanup not verified')
            except Exception as err:
                summary['cleanup_error'] = str(err)
                if failure is None:
                    failure = str(err)
        summary['finished'] = dt.datetime.now().astimezone().isoformat()
        (out/'result.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
        print('Probe passed:', summary['passed'], 'RAM cleanup verified:', summary['cleanup_verified'], flush=True)
    if failure is not None:
        print(failure, file=sys.stderr, flush=True)
    return 1 if failure is not None else 0


if __name__ == '__main__':
    raise SystemExit(main())
