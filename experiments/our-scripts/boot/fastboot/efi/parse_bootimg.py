import struct

path = "/mnt/d/YeisuQwQ/Downloads/elish-openfyde-port/mkbootimg/boot_v3.img"
with open(path, "rb") as f:
    data = f.read(4096 + 32)

magic = data[0:8]
kernel_size, ramdisk_size, os_version = struct.unpack("<III", data[8:20])
header_size = struct.unpack("<I", data[20:24])[0]
header_version = struct.unpack("<I", data[40:44])[0]
cmdline = data[44:44 + 1536].split(b"\x00", 1)[0]

print("magic:", magic)
print("kernel_size:", kernel_size)
print("ramdisk_size:", ramdisk_size)
print("os_version_raw:", os_version)
print("header_size:", header_size)
print("header_version:", header_version)
print("cmdline:", cmdline)
