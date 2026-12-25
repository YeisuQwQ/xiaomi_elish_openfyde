from pathlib import Path
import binascii
import re
import struct
import subprocess
import uuid
import zlib

base = Path(r'E:\AI2\tmp\elish-r150-cable\ramos-hw')
names = ['elish04-ramos-noreboot-TEMP-ONLY.img', 'elish04-ufs-ramos-boot-TEMP-ONLY.img', 'elish04-ufs-modusb-ready-TEMP-ONLY.img', 'elish04-BOOT-FROM-DISK-LINUX.img', 'fydeos-7.3.8-MICRO-DISK-BOOT.img', 'fydeos-7.3.8-PACFIX-DISK-BOOT.img']

def boot_sections(blob):
    assert blob[:8] == b'ANDROID!'
    ks, rs, version = struct.unpack_from('<II24xI', blob, 8)
    if version not in (3, 4):
        raise ValueError(f'unsupported header version {version}')
    start = 4096 + ((ks + 4095) & ~4095)
    assert ks and start + rs <= len(blob)
    return ks, rs, blob[4096:4096 + ks], blob[start:start + rs], blob[44:1580].split(b'\0', 1)[0]

def archives(k):
    for m in re.finditer(rb'\x1f\x8b\x08', k):
        start = m.start()
        try:
            d = zlib.decompressobj(31)
            if d.decompress(k[start:start + 65536], 6) != b'070701':
                continue
            d = zlib.decompressobj(31)
            frag = k[start:start + (16 << 20)]
            archive = d.decompress(frag, 32 << 20)
            if not d.eof:
                continue
            cur = 0
            files = {}
            while archive[cur:cur + 6] == b'070701':
                mode = int(archive[cur + 14:cur + 22], 16)
                size = int(archive[cur + 54:cur + 62], 16)
                n = int(archive[cur + 94:cur + 102], 16)
                path = archive[cur + 110:cur + 109 + n].decode().lstrip('./')
                off = (cur + 110 + n + 3) & ~3
                if path == 'TRAILER!!!':
                    yield start, len(frag) - len(d.unused_data), files
                    break
                files[path] = (mode, size, archive[off:off + min(size, 32)])
                cur = (off + size + 3) & ~3
        except (ValueError, zlib.error):
            continue

for name in names:
    p = base / name
    if not p.is_file():
        continue
    try:
        ks, rs, k, r, line = boot_sections(p.read_bytes())
    except (AssertionError, ValueError) as e:
        print(name, str(e))
        continue
    print(f'\n{name}: kernel={ks} ramdisk={rs} arm64={k[56:60] == b"ARMd"}')
    print('  header:', line.decode(errors='replace'))
    v = re.search(rb'Linux version [^\x00\n]+', k)
    print('  version:', v.group().decode(errors='replace')[:120] if v else 'not found')
    idx = k.find(b'IKCFG_ST')
    if idx >= 0:
        try:
            cfg = zlib.decompress(k[idx + 8:idx + 8 + 131072], 31).decode()
            for l in cfg.splitlines():
                if re.match(r'CONFIG_(CMDLINE(?:_FORCE)?|INITRAMFS_SOURCE|INITRAMFS_FORCE|SCSI_UFSHCD|SCSI_UFS_QCOM|EXT4_FS|EFIVAR_FS)=', l):
                    print(' ', l)
        except zlib.error as e:
            print('  config:', e)
    for part, payload in [('internal', k), ('external', r)]:
        for offset, size, files in archives(payload):
            first = files.get('init')
            second = files.get('sbin/init')
            print(f'  {part} cpio at {offset}, {size} bytes, {len(files)} entries, init={first}, sbin/init={second}')
    print('  markers:', [m.decode() for m in (b'e04mark', b'try_emulate_pac_user', b'ELISH DIRECT INIT', b'RAMOS RAM OS Loader') if m in k])

adb = [r'platform-tools\adb.exe', '-s', 'YOUR_SERIAL']
def dev(args):
    return subprocess.run(adb + args, capture_output=True, check=True, timeout=8).stdout

try:
    sector = int(dev(['shell', '-T', 'cat /sys/class/block/sda/queue/logical_block_size']).strip())
    assert sector in (512, 4096)
    full = dev(['exec-out', 'dd', 'if=/dev/block/sda', f'bs={sector}', 'count=6', '2>/dev/null'])
    h = full[sector:sector * 2]
    assert h[:8] == b'EFI PART'
    hlen, hcrc = struct.unpack_from('<II', h, 12)
    assert 92 <= hlen <= sector
    assert binascii.crc32(h[:16] + bytes(4) + h[20:hlen]) == hcrc
    lba, count, entry_len, ecrc = struct.unpack_from('<QIII', h, 72)
    assert lba >= 2 and 36 <= count <= 512 and 128 <= entry_len <= 512
    needed = lba + (count * entry_len + sector - 1) // sector
    assert needed <= 514
    full = dev(['exec-out', 'dd', 'if=/dev/block/sda', f'bs={sector}', f'count={needed}', '2>/dev/null'])
    entries = full[lba * sector:lba * sector + count * entry_len]
    assert len(entries) == count * entry_len and binascii.crc32(entries) == ecrc
    e = entries[35 * entry_len:36 * entry_len]
    label = e[56:128].decode('utf-16-le').split('\0', 1)[0]
    first, last = struct.unpack_from('<QQ', e, 32)
    assert label == 'linux' and last >= first and (last - first + 1) * sector == 71008518144
    print(f'\nsda36: verified GPT CRC and label; logical-sector={sector}; PARTUUID={uuid.UUID(bytes_le=e[16:32])}; bytes={(last-first+1)*sector}')
except (subprocess.SubprocessError, AssertionError, ValueError) as e:
    print(f'GPT verification could not finish: {type(e).__name__}: {e}')
