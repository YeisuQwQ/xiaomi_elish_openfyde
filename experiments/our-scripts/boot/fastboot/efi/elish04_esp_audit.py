import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import stat
import struct
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

import elish04_build as b
import elish04_efi_media as m


ADB = Path('/mnt/d/Apps/platform-tools/adb.exe')
DEVICE = 'YOUR_SERIAL'
NODE = '/dev/block/sda35'
BLOCK = 4096
ESP_SIZE = 536870912
WANT = (('EFI', 'BOOT', 'BOOTAA64.EFI'), ('EFI', 'BOOT', 'GRUB.CFG'))
REFERENCE = b.TOOLS/'elish-r150-recovery-20261221-222707-884/evidence/esp-EFI_BOOT_grub.cfg'


def adb(*args):
    return subprocess.check_output([ADB, '-s', DEVICE, *args], stdin=subprocess.DEVNULL,
                                   stderr=subprocess.PIPE, timeout=25)


def state():
    checks = [('get-state', b'recovery'), ('ro.product.device', b'elish'),
              ('ro.orangefox.version', b'25.01.18'), ('ro.boot.slot_suffix', b'_a')]
    for key, value in checks:
        result = adb(key) if key == 'get-state' else adb('shell', 'getprop', key)
        b.require(result.strip() == value, key)


class FAT:
    def __init__(self, reader, size):
        self.reader = reader
        self.size = size
        header = self.read(0, 512)
        self.sector = struct.unpack_from('<H', header, 11)[0]
        self.spc, reserved, copies, rootentries = struct.unpack_from('<BH BH', header, 13)
        small_sectors = struct.unpack_from('<H', header, 19)[0]
        count, fat_sectors, flags, version, root = struct.unpack_from('<IIHHI', header, 32)
        serial = struct.unpack_from('<I', header, 67)[0]
        b.require(header[510:512] == b'\x55\xaa' and self.sector in (512, 1024, 2048, 4096) and
                  self.spc in (1, 2, 4, 8, 16, 32, 64, 128) and self.spc*self.sector <= 65536 and
                  reserved > 0 and copies in (1, 2) and not rootentries and not small_sectors and
                  0 < count*self.sector <= size and fat_sectors > 0 and version == 0, 'unexpected FAT32 header')
        self.cluster = self.spc*self.sector
        self.fat_size = fat_sectors*self.sector
        self.data = (reserved+copies*fat_sectors)*self.sector
        self.max_cluster = (count*self.sector-self.data)//self.cluster+1
        active = flags & 15 if flags & 128 else 0
        b.require(active < copies and 2 <= root <= self.max_cluster and self.max_cluster*4 < self.fat_size,
                  'unexpected FAT32 geometry')
        self.root = root
        self.fat = (reserved+active*fat_sectors)*self.sector
        self.info = {'bytes_per_sector': self.sector, 'sectors_per_cluster': self.spc,
                     'volume_bytes': count*self.sector, 'volume_serial': f'{serial:08X}'}

    def read(self, start, length):
        align = start//BLOCK*BLOCK
        end = (start+length+BLOCK-1)//BLOCK*BLOCK
        b.require(0 <= align < end <= self.size and 0 < length <= 8*2**20, 'out of bounds')
        data = self.reader(align, end-align)
        b.require(len(data) == end-align, 'short read')
        return data[start-align:start-align+length]

    @lru_cache(maxsize=256)
    def fat_page(self, start):
        return self.read(start, BLOCK)

    def chain(self, first, limit):
        seen = set()
        now = first
        while now < 0x0ffffff8:
            b.require(2 <= now <= self.max_cluster and now not in seen and len(seen) < limit,
                      'invalid cluster chain')
            seen.add(now)
            yield now
            position = self.fat+now*4
            page = self.fat_page(position//BLOCK*BLOCK)
            now, = struct.unpack_from('<I', page, position % BLOCK)
            now &= 0x0fffffff

    def offset(self, cluster):
        return self.data+(cluster-2)*self.cluster

    def entry(self, directory, name):
        base, _, ext = name.partition('.')
        target = base.encode('ascii').ljust(8)+ext.encode('ascii').ljust(3)
        b.require(len(target)==11, name)
        for cluster in self.chain(directory, 64):
            data = self.read(self.offset(cluster), self.cluster)
            for pos in range(0, len(data), 32):
                entry = data[pos:pos+32]
                if entry[0] == 0:
                    raise FileNotFoundError(name)
                if entry[:11] != target or entry[11] & 8:
                    continue
                high, = struct.unpack_from('<H', entry, 20)
                low, size = struct.unpack_from('<HI', entry, 26)
                return high<<16 | low, size, bool(entry[11] & 16)
        raise FileNotFoundError(name)

    def file(self, parts):
        directory = self.root
        for name in parts[:-1]:
            directory, _, is_dir = self.entry(directory, name)
            b.require(is_dir, name)
        first, size, is_dir = self.entry(directory, parts[-1])
        b.require(not is_dir and 0 < size <= 8*2**20, parts)
        count = (size+self.cluster-1)//self.cluster
        clusters = list(self.chain(first, count))
        b.require(len(clusters)==count, 'short file chain')
        runs = []
        for cluster in clusters:
            if runs and runs[-1][0]+runs[-1][1]==cluster:
                start, length = runs[-1]
                runs[-1] = (start,length+1)
            else:
                runs.append((cluster,1))
        b.require(len(runs)<=48, 'unexpectedly fragmented ESP file')
        return b''.join(self.read(self.offset(start),length*self.cluster) for start,length in runs)[:size]


def read_device():
    state()
    b.require(adb('shell','readlink','/dev/block/by-name/esp').strip()==NODE.encode('ascii'), 'esp mapping')
    b.require(int(adb('shell','blockdev','--getsize64',NODE))==ESP_SIZE, 'esp size')
    def reader(offset, length):
        return adb('exec-out', f'dd if={NODE} bs={BLOCK} skip={offset//BLOCK} count={length//BLOCK} 2>/dev/null')
    fat = FAT(reader, ESP_SIZE)
    files = {'/'.join(parts):fat.file(parts) for parts in WANT}
    state()
    return fat.info, files


def report(info, files):
    rec = {'observed_at':dt.datetime.now().astimezone().isoformat(),'mode':'recovery','slot':'_a','node':NODE,
           'esp_bytes':ESP_SIZE,'volume':info,'operation':'bounded read-only; no mount','files':{}}
    for name, data in files.items():
        digest = hashlib.sha256(data).hexdigest()
        reference = m.PARENT_SHA if name.endswith('.EFI') else b.sha(REFERENCE)
        rec['files'][name] = {'sha256':digest,'bytes':len(data),'reference_sha256':reference,'matches_reference':digest==reference}
    try:
        cfg = gzip.decompress(adb('exec-out','cat','/proc/config.gz')).splitlines()
        rec['recovery_kexec_config'] = [line.decode('ascii') for line in cfg if b'CONFIG_KEXEC' in line]
    except (subprocess.CalledProcessError, OSError):
        rec['recovery_kexec_config'] = None
    state()
    output = Path(tempfile.mkdtemp(prefix='esp-audit-',dir=m.BASE))/'identity.json'
    output.write_text(json.dumps(rec,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(rec,indent=2), flush=True)
    print(output, flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--test-image', type=Path)
    p.add_argument('--device-readonly', action='store_true')
    options=p.parse_args()
    b.require(bool(options.test_image)!=options.device_readonly and os.geteuid()!=0,'select one read-only source')
    if options.device_readonly:
        report(*read_device())
        return
    image=options.test_image.resolve(strict=True)
    b.require(image.is_relative_to(b.LAB) and stat.S_ISREG(image.stat().st_mode),image)
    with image.open('rb') as f:
        def reader(offset,length):
            f.seek(offset+m.START*512)
            return f.read(length)
        parsed=FAT(reader,(image.stat().st_size-m.START*512-4096)//4096*4096)
        b.require(hashlib.sha256(parsed.file(WANT[0])).hexdigest()==m.PARENT_SHA,'fixture hash')
        print('Read-only FAT32 fixture matched project EFI:',parsed.info,flush=True)


if __name__=='__main__':
    main()
