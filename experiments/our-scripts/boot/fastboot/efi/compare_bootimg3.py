import struct
import hashlib
import zlib

boot_v3_path = "/mnt/d/YeisuQwQ/Downloads/elish-openfyde-port/mkbootimg/boot_v3.img"
edk2_path = "/home/yeisu/chromaos-port/xiaomi-elish-linux/dist/firmware-candidate-01/edk2-boot.img"

with open(boot_v3_path, "rb") as f:
    v3_full = f.read()

v3_kernel_size = struct.unpack("<I", v3_full[8:12])[0]
v3_kernel_payload = v3_full[4096:4096 + v3_kernel_size]

decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
v3_decompressed = decompressor.decompress(v3_kernel_payload)
v3_decompressed += decompressor.flush()
trailing = decompressor.unused_data

print("v3 decompressed size:", len(v3_decompressed))
print("v3 decompressed sha256:", hashlib.sha256(v3_decompressed).hexdigest())
print("v3 decompressed first 32 bytes:", v3_decompressed[:32])
print("v3 decompressed last 32 bytes:", v3_decompressed[-32:])
print("trailing data length:", len(trailing))
print("trailing data first 64 bytes:", trailing[:64])
print("trailing data last 32 bytes:", trailing[-32:])

with open(edk2_path, "rb") as f:
    edk2_full = f.read()

kernel_size, kernel_addr = struct.unpack("<II", edk2_full[8:16])
page_size = struct.unpack("<I", edk2_full[36:40])[0]
edk2_kernel_payload = edk2_full[page_size:page_size + kernel_size]

print()
print("edk2 kernel_addr:", hex(kernel_addr))
print("edk2 kernel_payload sha256:", hashlib.sha256(edk2_kernel_payload).hexdigest())
print("edk2 kernel_payload size:", len(edk2_kernel_payload))
print("edk2 kernel_payload first 32 bytes:", edk2_kernel_payload[:32])
print("edk2 kernel_payload last 32 bytes:", edk2_kernel_payload[-32:])
print()
print("v3_decompressed == edk2_kernel_payload:", v3_decompressed == edk2_kernel_payload)
