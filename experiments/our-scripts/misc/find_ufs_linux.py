import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
kill -9 6209 2>/dev/null || true
echo "=== all block devices ==="
ls -la /sys/class/block/ 2>/dev/null | head -n 40
echo "=== udev properties or /proc/partitions ==="
cat /proc/partitions
echo "=== scan /sys/class/block/*/size for 0x1088700000 (decimal 7118307328 sectors -> size in 512B sectors = 0x54438000) ==="
# 0x1088700000 bytes / 512 = 0x8443800 sectors = 138811392 sectors
python3 - <<'EOF'
import os, glob
target_sectors = 0x1088700000 // 512
print('Target sectors:', target_sectors)
for blk in sorted(glob.glob('/sys/class/block/sd*') + glob.glob('/sys/class/block/sda*')):
    name = os.path.basename(blk)
    try:
        sec = int(open(f'{blk}/size').read().strip())
        uevent = open(f'{blk}/uevent').read()
        if sec == target_sectors or 'PARTNAME=linux' in uevent or 'PARTN=' in uevent:
            print(f'MATCH {name}: sectors={sec} uevent={uevent.strip().replace(chr(10), ", ")}')
    except Exception as e:
        pass
EOF
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
