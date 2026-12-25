from pathlib import Path
import subprocess as s

# Check how official FydeOS boots from physical 'linux' partition: root=/dev/disk/by-partlabel/linux? Check previous boot cmdlines in files on E:
d = Path('/mnt/e/AI2/tmp')
for p in sorted(d.glob('**/*cmdline*'))[:20]:
    try:
        t = p.read_text(errors='replace').strip()
        if t and len(t) < 500 and ('root=' in t or 'linux' in t):
            print(p, '=>', t[:250])
    except Exception:
        pass

# Check chromeos_startup flags without --encrypted_stateful (default on FydeOS when ext4 linux partition used):
# On FydeOS official install on 'linux' partition: GPT has p1=stateful (encrypted or ext4?) and p36=linux? Let's check our ram-fydeos-gpt.raw GPT layout!
raw = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44/ram-fydeos-gpt.raw')
r = s.run(['sgdisk', '-p', str(raw)], capture_output=True, text=True)
print('=== GPT layout of ram-fydeos-gpt.raw ===')
print(r.stdout)
