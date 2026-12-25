import os
import hashlib
import subprocess
import sys
from pathlib import Path


PROJECT = Path('/home/yeisu/chromaos-port')
LAB = PROJECT / 'platform2-build-r150/stateful-lab'
ROOT = PROJECT / 'xiaomi-elish-linux/build/fw-work/rootfs'


def main():
    stage = Path(sys.argv[1]).resolve(strict=True)
    if stage.name != 'stage' or stage.parent.parent != LAB or not stage.parent.name.startswith('openssl-lab.'):
        raise SystemExit('Expected an isolated OpenSSL stage')
    source = stage.parent / 'openssl-3.2.1'
    certs = source / 'test/recipes/90-test_blocklist_data'
    work = stage.parent / 'policy-smoke'
    work.mkdir(exist_ok=False)
    config = work / 'empty-test-config.cnf'
    config.touch(exist_ok=False)
    env = {'PATH': '/usr/bin:/bin', 'HOME': str(work), 'LC_ALL': 'C',
           'OPENSSL_CONF': str(config)}
    cases = {'known-good-chain': ('', 0),
             'listed-intermediate': ('serial 01e3b49aa18d8aa981256950b8\n', 2),
             'listed-leaf': ('serial eaab738ecc290675020000000047d911\n', 2)}
    for name, (blocked, expected) in cases.items():
        path = work / f'{name}.blocklist'
        path.write_text(blocked, encoding='ascii')
        args = ['qemu-aarch64', '-cpu', 'cortex-a76', '-L', ROOT,
                ROOT / 'lib64/ld-linux-aarch64.so.1', '--inhibit-cache', '--library-path',
                f'{stage}:{ROOT}/lib64:{ROOT}/usr/lib64', source / 'apps/openssl',
                'verify', '-attime', '1572562800', '-CAfile', certs / 'globalsign.pem',
                '-untrusted', certs / 'gts.pem', certs / 'google.pem']
        out = subprocess.run(list(map(str, args)), env={**env, 'OPENSSL_BLOCKLIST_PATH': os.fspath(path)},
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
        (work / f'{name}.log').write_text(out.stdout + out.stderr, encoding='utf-8')
        if out.returncode != expected:
            raise SystemExit(f'{name}: expected {expected}, got {out.returncode}: {out.stdout}{out.stderr}')
        print(f'{name}: expected exit {out.returncode}', flush=True)
    with (stage / 'VERIFIED.sha256').open('x', encoding='ascii') as stream:
        for name in ('libcrypto.so.3', 'libssl.so.3'):
            stream.write(f'{hashlib.sha256((stage / name).read_bytes()).hexdigest()}  {name}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
