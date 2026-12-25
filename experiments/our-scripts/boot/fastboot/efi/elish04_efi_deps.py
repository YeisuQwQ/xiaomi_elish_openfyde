import json
import os
from pathlib import Path

import elish04_build as b


WORKSPACE = b.TOOLS / 'elish-r150-uefi-lab'
FIRMWARE = 'qemu-efi-aarch64=2025.02-8+deb13u1'
PARSER = 'grub-common=2.12-9+deb13u4'


def acquire(root, spec):
    name, version = spec.split('=')
    rows = b.run(['apt-cache', 'show', spec]).strip().split('\n\n')
    records = [dict(l.split(': ', 1) for l in row.splitlines() if ': ' in l and not l[0].isspace()) for row in rows]
    candidates = [r for r in records if r.get('Version') == version and r.get('Package') == name]
    b.require(len(candidates) == 1, spec)
    ref = candidates[0]
    dest = root / name
    dest.mkdir()
    b.run(['apt-get', 'download', spec], cwd=dest, log=dest/'apt-download.log', timeout=150)
    files = list(dest.glob('*.deb'))
    b.require(len(files) == 1 and files[0].stat().st_size == int(ref['Size']), name)
    b.pin(files[0], ref['SHA256'])
    b.run(['dpkg-deb', '-x', files[0], dest/'pkg'])
    return {'package': name, 'version': version, 'architecture': ref['Architecture'], 'repository_path': ref['Filename'],
            'sha256': ref['SHA256'], 'downloaded': str(files[0])}


def main():
    b.require(Path(__file__).resolve().parent == b.TOOLS and not os.geteuid() == 0, 'wrong location or uid')
    WORKSPACE.mkdir(exist_ok=True)
    b.require(WORKSPACE.resolve() == WORKSPACE, WORKSPACE)
    root = WORKSPACE / 'debian-fixture'
    root.mkdir()
    records = [acquire(root, spec) for spec in (FIRMWARE, PARSER)]
    (root/'provenance.json').write_text(json.dumps(records, indent=2)+'\n', encoding='utf-8')
    fw_dir = root/'qemu-efi-aarch64/pkg/usr/share/AAVMF'
    print('QEMU firmware:', [(f.name, f.stat().st_size) for f in sorted(fw_dir.glob('*.fd'))], flush=True)
    print('Offline fixture:', root, flush=True)


if __name__ == '__main__':
    main()
