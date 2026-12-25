import struct
import hashlib

boot_v3_path = "/mnt/d/YeisuQwQ/Downloads/elish-openfyde-port/mkbootimg/boot_v3.img"
edk2_path = "/home/yeisu/chromaos-port/xiaomi-elish-linux/dist/firmware-candidate-01/edk2-boot.img"

with open(boot_v3_path, "rb") as f:
    full = f.read()

total_size = len(full)
kernel_size, ramdisk_size, os_version = struct.unpack("<III", full[8:20])
page_size = 4096
header_pages = 1
kernel_offset = header_pages * page_size
kernel_payload = full[kernel_offset:kernel_offset + kernel_size]

with open(edk2_path, "rb") as f:
    edk2_data = f.read()

print("boot_v3.img total size:", total_size)
print("kernel_size field:", kernel_size)
print("ramdisk_size field:", ramdisk_size)
print("edk2-boot.img size:", len(edk2_data))
print("kernel_payload sha256:", hashlib.sha256(kernel_payload).hexdigest())
print("edk2-boot.img sha256:", hashlib.sha256(edk2_data).hexdigest())
print("kernel_payload == edk2_data (exact):", kernel_payload == edk2_data)
print("edk2_data starts with kernel_payload:", edk2_data[:len(kernel_payload)] == kernel_payload)
print("kernel_payload starts with edk2_data[:len]:", kernel_payload[:len(edk2_data)] == edk2_data if len(edk2_data) <= len(kernel_payload) else "n/a (edk2 longer)")
print("first 16 bytes kernel_payload:", kernel_payload[:16])
print("first 16 bytes edk2_data:", edk2_data[:16])
print("last 16 bytes kernel_payload:", kernel_payload[-16:])
print("last 16 bytes edk2_data:", edk2_data[-16:])
