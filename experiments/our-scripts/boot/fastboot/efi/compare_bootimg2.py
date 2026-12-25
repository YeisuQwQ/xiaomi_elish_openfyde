import struct
import hashlib
import gzip

boot_v3_path = "/mnt/d/YeisuQwQ/Downloads/elish-openfyde-port/mkbootimg/boot_v3.img"
edk2_path = "/home/yeisu/chromaos-port/xiaomi-elish-linux/dist/firmware-candidate-01/edk2-boot.img"

with open(boot_v3_path, "rb") as f:
    v3_full = f.read()

print("DEBUG v3_full length:", len(v3_full))
v3_kernel_size = struct.unpack("<I", v3_full[8:12])[0]
print("DEBUG v3_kernel_size:", v3_kernel_size)
v3_kernel_payload = v3_full[4096:4096 + v3_kernel_size]
print("DEBUG v3_kernel_payload length:", len(v3_kernel_payload))
print("DEBUG v3_kernel_payload first 16 bytes:", v3_kernel_payload[:16])
print("DEBUG v3_kernel_payload last 16 bytes:", v3_kernel_payload[-16:])

v3_decompressed = gzip.decompress(v3_kernel_payload)
print("v3 gzip decompressed size:", len(v3_decompressed))
print("v3 decompressed sha256:", hashlib.sha256(v3_decompressed).hexdigest())
print("v3 decompressed first 32 bytes:", v3_decompressed[:32])
print("v3 decompressed last 32 bytes:", v3_decompressed[-32:])

with open(edk2_path, "rb") as f:
    edk2_full = f.read()

magic = edk2_full[0:8]
kernel_size, kernel_addr = struct.unpack("<II", edk2_full[8:16])
ramdisk_size, ramdisk_addr = struct.unpack("<II", edk2_full[16:24])
second_size, second_addr = struct.unpack("<II", edk2_full[24:32])
tags_addr = struct.unpack("<I", edk2_full[32:36])[0]
page_size = struct.unpack("<I", edk2_full[36:40])[0]
header_version = struct.unpack("<I", edk2_full[40:44])[0]
os_version = struct.unpack("<I", edk2_full[44:48])[0]
name = edk2_full[48:64].split(b"\x00", 1)[0]
cmdline = edk2_full[64:576].split(b"\x00", 1)[0]

print()
print("edk2 magic:", magic)
print("edk2 kernel_size:", kernel_size, "kernel_addr:", hex(kernel_addr))
print("edk2 ramdisk_size:", ramdisk_size, "ramdisk_addr:", hex(ramdisk_addr))
print("edk2 second_size:", second_size)
print("edk2 tags_addr:", hex(tags_addr))
print("edk2 page_size:", page_size)
print("edk2 header_version:", header_version)
print("edk2 os_version:", os_version)
print("edk2 name:", name)
print("edk2 cmdline:", cmdline)

if page_size > 0:
    edk2_kernel_offset = page_size
    edk2_kernel_payload = edk2_full[edk2_kernel_offset:edk2_kernel_offset + kernel_size]
    print()
    print("edk2 kernel_payload sha256:", hashlib.sha256(edk2_kernel_payload).hexdigest())
    print("edk2 kernel_payload first 32 bytes:", edk2_kernel_payload[:32])
    print("matches v3 decompressed exactly:", edk2_kernel_payload == v3_decompressed)
