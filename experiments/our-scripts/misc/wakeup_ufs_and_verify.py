import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

remote_py = r'''import os, struct, subprocess, fcntl

# Kill stuck readers safely by PID
out = subprocess.run(['ps', '-eo', 'pid,args'], capture_output=True, text=True).stdout
for l in out.splitlines():
    if '/tmp/vgpt.py' in l and 'python3' in l:
        try:
            pid = int(l.strip().split()[0])
            os.kill(pid, 9)
        except Exception:
            pass

base = '/sys/bus/platform/devices/1d84000.ufshc'
def wf(path, val):
    try:
        open(path, 'w').write(val)
        return 'OK'
    except Exception as e:
        return f'ERR {e}'

print('power/control -> on:', wf(base + '/power/control', 'on'))
print('auto_hibern8 -> 0:', wf(base + '/auto_hibern8', '0\n'))
# Also disable device runtime PM via power/runtime_autosuspend_delay_ms & runtime_suspend
print('runtime_status now:', open(base + '/power/runtime_status').read().strip())

# Read partition table from kernel's own /sys/block/sda/sda*/size and start sectors (no block device read needed to find partition boundaries, plus read LBA1 to confirm GPT!)
parts = []
for i in range(1, 40):
    name = f'sda{i}'
    szp = f'/sys/class/block/{name}/size'
    stp = f'/sys/class/block/{name}/start'
    if os.path.exists(szp):
        sec = int(open(szp).read().strip())
        start = int(open(stp).read().strip())
        parts.append((i, start, sec))
print(f'Found {len(parts)} partitions in sysfs')

# Now try reading a single 4KB sector from /dev/sda with O_DIRECT|O_NONBLOCK or simple open with 5s alarm
import signal
def handler(sig, frame):
    raise TimeoutError('BLOCK_READ_TIMEOUT')
signal.signal(signal.SIGALRM, handler)
try:
    signal.alarm(5)
    fd = os.open('/dev/sda', os.O_RDONLY)
    data = os.pread(fd, 4096, 0)  # pread uses pread64 syscall
    signal.alarm(0)
    os.close(fd)
    print('PREAD 4096 bytes OK, magic check:', data[510:512])
    # Also read GPT entry array at LBA 2
    fd = os.open('/dev/sda', os.O_RDONLY)
    gpt_hdr = os.pread(fd, 512, 512)
    ent_off = struct.unpack_from('<Q', gpt_hdr, 72)[0] * 512
    ents = os.pread(fd, 128*128, ent_off)
    os.close(fd)
    for i in range(128):
        ent = ents[i*128:(i+1)*128]
        if ent[:16] == b'\x00'*16:
            continue
        first_lba = struct.unpack_from('<Q', ent, 32)[0]
        last_lba = struct.unpack_from('<Q', ent, 40)[0]
        nm = ent[56:128].decode('utf-16-le', 'replace').rstrip('\x00')
        if nm.lower() in ('linux', 'state', 'boot_a', 'boot_b', 'super', 'userdata', 'cust'):
            print(f'GPT entry sda{i+1}: NAME="{nm}" first_lba={first_lba} bytes={(last_lba-first_lba+1)*512}')
except TimeoutError as e:
    print('PREAD TIMEOUT:', e)
'''

sftp = c.open_sftp()
with sftp.file('/tmp/wake_ufs.py', 'w') as f:
    f.write(remote_py)
sftp.close()

stdin, so, se = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; timeout 25 python3 -u /tmp/wake_ufs.py > /tmp/wake_res.txt 2>&1; echo EXIT=$? >> /tmp/wake_res.txt', timeout=40)
so.read()
c.close()

import time
time.sleep(1)
c2 = paramiko.SSHClient()
c2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c2.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
_, so2, _ = c2.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat /tmp/wake_res.txt; dmesg | tail -n 10', timeout=10)
print(so2.read().decode('utf-8', 'replace'))
c2.close()
