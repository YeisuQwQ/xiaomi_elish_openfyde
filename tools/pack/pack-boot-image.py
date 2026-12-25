#!/usr/bin/env python3
"""Pack a Xiaomi-compatible Android boot header v3 image (1580-byte header, 4096 alignment)."""
from pathlib import Path
import argparse, hashlib, struct


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kernel', type=Path, required=True, help='Uncompressed ARM64 kernel Image (ARMd magic at offset 56)')
    parser.add_argument('--ramdisk', type=Path, help='Optional external ramdisk file')
    parser.add_argument('--cmdline', default='root=/dev/sda36 rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 console=ttyMSM0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect')
    parser.add_argument('--out', type=Path, required=True, help='Output boot.img path')
    args = parser.parse_args()

    kimg = args.kernel.read_bytes()
    if len(kimg) < 64 or kimg[56:60] != b'ARMd':
        raise SystemExit('Kernel Image does not have ARM64 ARMd magic at offset 56')
    ramdisk = args.ramdisk.read_bytes() if args.ramdisk else b''
    cmdline = args.cmdline.encode('utf-8')
    if len(cmdline) > 1535:
        raise SystemExit('cmdline must be <= 1535 bytes')

    header_size = 1580
    # Xiaomi elish ABL verified header: magic[8], 8 x uint32, header_version=3, cmdline[1536]
    header = struct.pack(
        '<8s8II',
        b'ANDROID!',
        len(kimg),
        len(ramdisk),
        (12 << 11),  # os_version (Android 12.0.0), matches proven boots
        header_size,
        0, 0, 0, 0,  # reserved[4]
        3,           # header_version
    ) + cmdline.ljust(1536, b'\x00')
    assert len(header) == header_size, len(header)

    align = lambda b: b + b'\x00' * ((-len(b)) % 4096)
    out = align(header) + align(kimg) + align(ramdisk)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(out)
    print(f'Packed boot image: {args.out} ({len(out)} bytes)')
    print(f'SHA256: {hashlib.sha256(out).hexdigest()}')


if __name__ == '__main__':
    main()
