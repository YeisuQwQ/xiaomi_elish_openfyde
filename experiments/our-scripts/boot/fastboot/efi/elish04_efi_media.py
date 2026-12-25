import json
import os
import shutil
import struct
import tarfile
import tempfile
from pathlib import Path

import elish04_build as b


BASE = b.TOOLS / 'elish-r150-uefi-lab'
DEPS = BASE / 'debian-fixture'
BIN = DEPS / 'grub-common/pkg/usr/bin'
MODS = DEPS / 'arm64-apt/pkg/usr/lib/grub/arm64-efi'
FIRMWARE = DEPS / 'qemu-efi-aarch64/pkg/usr/share/AAVMF'
BUILD = b.OUT / 'build-hsdid__z'
INITRAMFS = BUILD / 'elish04-probe-only.cpio.zst'
INITRAMFS_SHA = 'c49d70df4e607dbdaeb2f7c88758090aed5349286d57da873173bfa1e2681a0d'
DTB = b.KERNEL.with_name('elish-csot.dtb')
DTB_SHA = '3d93e70a7af5206111847e76e3ac5e08b30336f8ada1b3622c7a49f36d92c997'
MARKER = 'ELISH04-C04-1223-9EA1.TAG'
PARENT = b.PROJECT / 'esp/EFI/BOOT/BOOTAA64.EFI'
PARENT_SHA = '1a528994733e1fe64ea09519c3e8f7b4c07288a773e98c04d95d523a30b0f5f4'
CMDLINE = 'root=/dev/ram0 rootfstype=ramfs ro rdinit=/init init=/elish04-no-disk-root panic=0 acpi=off clk_ignore_unused pd_ignore_unused loglevel=7'
FILES = ('Image', 'board.dtb', 'probe-only.cpio.zst', MARKER)
MODULES = ('normal', 'memdisk', 'tar', 'part_gpt', 'part_msdos', 'fat', 'regexp', 'linux', 'fdt',
           'boot', 'echo', 'test', 'sleep', 'hashsum', 'gcry_sha256', 'chain', 'search', 'search_fs_uuid',
           'search_fs_file', 'ls', 'halt')
START = 2048
NSECT = 512 * 2**11
LABEL = 'ELISH04RAM'
FAT_SERIAL = 'E1041223'
FAT_UUID = 'E104-1223'


def deps():
    for path in (DEPS/'provenance.json', DEPS/'arm64-apt/provenance.json'):
        records = json.loads(path.read_text())
        for record in records if isinstance(records, list) else [records]:
            f = Path(record['downloaded'])
            b.require(f.is_relative_to(DEPS), f)
            b.pin(f, record.get('sha256', record.get('SHA256')))
    b.require((FIRMWARE/'AAVMF_CODE.fd').stat().st_size == 64*2**20 and (FIRMWARE/'AAVMF_VARS.fd').stat().st_size == 64*2**20, 'UEFI test firmware size')
    for f in [BIN/'grub-mkimage', BIN/'grub-script-check', *[MODS/(m+'.mod') for m in MODULES]]:
        b.require(f.is_file(), f)


def efi_app(f):
    d = f.read_bytes()
    pe, = struct.unpack_from('<I', d, 60)
    b.require(d[:2] == b'MZ' and d[pe:pe+4] == b'PE\0\0' and struct.unpack_from('<H',d,pe+4)[0] == 0xaa64 and
              struct.unpack_from('<H',d,pe+24)[0] == 0x20b and struct.unpack_from('<H',d,pe+24+68)[0] == 10, 'not an AArch64 EFI app')


def payload_config(physical, checksum='(memdisk)/payload.sha256'):
    console = 'tty0 fbcon=font:VGA8x8' if physical else 'ttyAMA0,115200'
    return '\n'.join([
        'set pager=0',
        'function fail {',
        '  echo "ELISH04-EFI STOP $1"',
        '  while [ 1 = 1 ]; do sleep 30; done',
        '  halt',
        '}',
        'echo "ELISH04-EFI BEGIN"',
        f'if ! search --no-floppy --fs-uuid --set=diagdev {FAT_UUID}; then fail volume-uuid; fi',
        "if ! regexp '^hd[0-9]+,gpt1$' \"$diagdev\"; then fail volume-layout; fi",
        'set root="$diagdev"',
        'echo "ELISH04-EFI VOLUME=$root"',
        f'if [ ! -f /ELISH04/{MARKER} ]; then fail marker; fi',
        f"if hashsum --hash sha256 --check '{checksum}'; then",
        '  echo "ELISH04-EFI VERIFIED"',
        'else',
        '  fail payload-hash',
        'fi',
        f'if ! linux /ELISH04/Image console={console} {CMDLINE}; then fail linux; fi',
        'if ! devicetree /ELISH04/board.dtb; then fail dtb; fi',
        'if ! initrd /ELISH04/probe-only.cpio.zst; then fail initrd; fi',
        'echo "ELISH04-EFI BOOT RAM ONLY"',
        'boot',
        'fail boot-returned',
        '',
    ])


def build_grub(work, cfg, out, hashes=None):
    b.require(work.resolve()==work and out.parent.is_dir(), work)
    script = work/'early-grub.cfg'
    script.write_text(cfg, encoding='ascii')
    b.run([BIN/'grub-script-check', script])
    early = work/'startup.cfg'
    early.write_text('normal "(memdisk)/boot/grub/grub.cfg"\necho "ELISH04-EFI STOP normal-returned"\nhalt\n', encoding='ascii')
    b.run([BIN/'grub-script-check', early])
    inventory = work/'inventory.tar'
    with tarfile.open(inventory, 'w', format=tarfile.USTAR_FORMAT) as tar:
        tar.add(script, arcname='boot/grub/grub.cfg', recursive=False)
        if hashes is not None:
            tar.add(hashes, arcname='payload.sha256', recursive=False)
    args = [BIN/'grub-mkimage', '-d', MODS, '-O', 'arm64-efi', '-c', early, '-m', inventory, '-o', out]
    b.run([*args, *MODULES], log=work/'grub-build.log')
    efi_app(out)


def prepare(work, tree, dtb, physical, initramfs=INITRAMFS):
    b.require(not tree.exists() and tree.parent==work and work.resolve()==work, tree)
    b.require(initramfs==INITRAMFS or (not physical and initramfs.parent==work), initramfs)
    efi = tree/'EFI/BOOT'
    efi.mkdir(parents=True)
    data = tree/'ELISH04'
    data.mkdir()
    for name, src in zip(FILES[:3], (b.KERNEL, dtb, initramfs), strict=True):
        shutil.copyfile(src, data/name)
        b.require(b.sha(src)==b.sha(data/name), name)
    (data/MARKER).write_text('elish candidate 04 RAM-only diagnostic\n', encoding='ascii')
    hashes = work/'payload.sha256'
    hashes.write_text(''.join(f'{b.sha(data/f)}  /ELISH04/{f}\n' for f in FILES), encoding='ascii')
    build_grub(work, payload_config(physical), efi/'BOOTAA64.EFI', hashes)
    shutil.copyfile(hashes,data/'payload.sha256')
    config = data/'boot-direct.cfg'
    config.write_text(payload_config(physical, '/ELISH04/payload.sha256'), encoding='ascii')
    b.run([BIN/'grub-script-check', config])


def disk(work, tree, filename='removable-gpt.img', serial=FAT_SERIAL):
    b.require(work.resolve()==work and tree.is_dir() and tree.resolve()==tree and Path(filename).name==filename, work)
    image = work/filename
    with image.open('xb') as stream:
        stream.truncate(NSECT*512)
    count = NSECT-START-2048
    b.require(image.is_file() and image.stat().st_nlink==1, image)
    b.run(['sgdisk','--new=1:2048:','--typecode=1:ef00','--change-name=1:ELISH04RAM',image],log=work/'gpt-create.log')
    info = json.loads(b.run(['sfdisk','--json',image]))['partitiontable']
    info1, = info['partitions']
    b.require(info['sectorsize']==512 and info1['start']==START and count<=info1['size'] and info1['name']==LABEL, info)
    size=info1['size']
    part=work/'removable.fat'
    with part.open('xb') as stream:
        stream.truncate(size*512)
    b.run(['mkfs.fat','-F','32','-n',LABEL,'-i',serial,part])
    b.run(['mcopy','-s','-i',part,*sorted(tree.iterdir()),'::/'])
    b.run(['fsck.fat','-n',part],log=work/'fsck-fat.log')
    b.run(['dd', f'if={part}', f'of={image}', 'bs=1M', 'seek=1', 'conv=notrunc,sparse,fsync', 'status=none'])
    b.run(['sgdisk','--verify',image],log=work/'gpt-verify.log')
    with (work/'partition-table.json').open('x') as fp:
        json.dump(info, fp, indent=2)
    for src in sorted(tree.rglob('*')):
        if not src.is_file():
            continue
        dst=work/'readback'/src.relative_to(tree)
        dst.parent.mkdir(parents=True,exist_ok=True)
        b.run(['mcopy','-i',f'{image}@@{START*512}','::/'+src.relative_to(tree).as_posix(),dst],timeout=90)
        b.require(b.sha(src)==b.sha(dst), src)
    return image


def inputs():
    b.require(not os.geteuid()==0 and BASE.resolve(strict=True)==BASE and shutil.disk_usage('/mnt/e').free>5*2**30, 'wrong workspace or storage')
    b.pin(INITRAMFS, INITRAMFS_SHA)
    b.pin(b.KERNEL, b.KERNEL_HASH)
    b.pin(DTB, DTB_SHA)
    b.pin(PARENT, PARENT_SHA)
    b.pin(b.QEMU, b.QEMU_HASH)
    deps()


def main():
    inputs()
    work=Path(tempfile.mkdtemp(prefix='c04-efi-media.', dir=b.LAB))
    print('MEDIA', work, flush=True)
    tree=work/'usb-files'
    prepare(work,tree,DTB,True)
    image=disk(work,tree)
    (work/'host-files.json').write_text(json.dumps({'kernel_sha256':b.KERNEL_HASH,'csot_dtb_sha256':DTB_SHA,
        'initramfs_sha256':INITRAMFS_SHA,'efi_sha256':b.sha(tree/'EFI/BOOT/BOOTAA64.EFI'),
        'image_sha256':b.sha(image),'image_bytes':image.stat().st_size,'physical_handoff_tested':False,
        'flash_authorized':False,'layout':'external FAT32 only','cmdline':CMDLINE}, indent=2)+'\n')
    print('Candidate temporary EFI layout prepared:', image, flush=True)


if __name__ == '__main__':
    main()
