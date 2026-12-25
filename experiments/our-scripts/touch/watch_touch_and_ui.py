import paramiko
import time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

# Read touch events on event5 (ElisTouchScreen) for 10s to confirm bridge outputs when finger touches
cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cat > /tmp/rd_ev.py <<'EOF'
import select, struct, time
fd = open('/dev/input/event5', 'rb', buffering=0)
t0 = time.time()
cnt = 0
xy = []
while time.time() - t0 < 10:
    r, _, _ = select.select([fd], [], [], 0.2)
    if r:
        data = fd.read(24 * 16)
        for i in range(0, len(data), 24):
            if len(data) - i < 24: break
            _, _, typ, code, val = struct.unpack('llHHi', data[i:i+24])
            cnt += 1
            if typ == 3 and code == 53 and len(xy) < 4:
                xy.append(val)
print(f'TOUCH BRIDGE 10s: events={cnt} first_x={xy}')
EOF
python3 /tmp/rd_ev.py
'''
_, so, se = c.exec_command(cmd, timeout=20)
print(so.read().decode('utf-8', 'replace'))
c.close()
