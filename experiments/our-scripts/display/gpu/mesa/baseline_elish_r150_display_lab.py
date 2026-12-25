import json
import tempfile
from pathlib import Path

import elish_stateful_lab as lab
import boot_elish_r150_chrome_lab as chrome_lab


def main():
    lab.require(lab.run(['findmnt', '-n', '-o', 'UUID', '--mountpoint', chrome_lab.SDK]).strip() ==
                '8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2', 'Expected the E-drive build volume')
    kernel_sha = chrome_lab.verify_kernel()
    lab.file_check(chrome_lab.ROOT_IMAGE)
    lab.file_check(chrome_lab.DISK_TEMPLATE)
    template = json.loads((chrome_lab.TEMPLATE / 'disk-layouts.json').read_text())
    mapping = template['cases']['layout-state']
    work = Path(tempfile.mkdtemp(prefix='ab-display-', dir=lab.LAB))
    print(f'Display baseline directory: {work}', flush=True)
    empty = work / 'empty-stage'
    empty.mkdir()
    root, root_sha, free_blocks = chrome_lab.make_root(work, empty)
    disk, mapping = chrome_lab.make_disk(work, root, root_sha, template)
    layouts = {**template, 'kernel': str(chrome_lab.KERNEL), 'kernel_sha256': kernel_sha,
               'kernelrelease': chrome_lab.KERNEL_RELEASE,
               'cases': {'layout-state': {**mapping, 'disk': str(disk), 'root_sha256': root_sha,
                                           'template': str(chrome_lab.DISK_TEMPLATE)}}}
    (work / 'disk-layouts.json').write_text(json.dumps(layouts, indent=2) + '\n')
    result = chrome_lab.boot_display(work, disk, chrome_lab.KERNEL, 300)
    (work / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result['evidence'], ensure_ascii=False), flush=True)
    print(f'Frames: {len(result["frames"])}; input: {result["input"]}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
