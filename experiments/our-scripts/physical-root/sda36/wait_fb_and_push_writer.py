import subprocess, time, socket, struct, threading

fb = r'platform-tools\fastboot.exe'
print('Watching for Fastboot...', flush=True)
while True:
    o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
    if 'fastboot' in o and 'YOUR_SERIAL' in o:
        print('Fastboot detected!', flush=True)
        break
    time.sleep(3)

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', r'E:\AI2\tmp\elish-r150-cable\disk-install\ufs-writer-boot.img'], check=True, timeout=60)
print('Booted UFS writer kernel. Waiting for RNDIS link + port 9999...', flush=True)

# Reset RNDIS network adapter in Windows after 15s so Windows re-binds to new RNDIS instance cleanly
time.sleep(12)
subprocess.run(['powershell', '-NoProfile', '-Command', '''
$p = Get-PnpDevice -PresentOnly | Where-Object { $_.FriendlyName -like 'Remote NDIS*' }
if ($p) { Disable-PnpDevice -InstanceId $p.InstanceId -Confirm:$false -ErrorAction SilentlyContinue; Start-Sleep -Seconds 2; Enable-PnpDevice -InstanceId $p.InstanceId -Confirm:$false -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 5
Get-NetAdapter -IncludeHidden | Where-Object { $_.InterfaceDescription -match 'RNDIS|Remote' } | ForEach-Object {
  Remove-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue
  New-NetIPAddress -InterfaceIndex $_.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null
}
'''], capture_output=True, timeout=40)

# Read raw rootfs and send to tablet on 10.77.0.1:9999
data_path = r'E:\AI2\tmp\elish-r150-cable\disk-install\rootfs.raw'
import os
total_bytes = os.path.getsize(data_path)

for attempt in range(40):
    try:
        s = socket.create_connection(('10.77.0.1', 9999), timeout=5)
        s.settimeout(600)
        print(f'Connected to tablet writer on attempt {attempt}! Sending {total_bytes} bytes...', flush=True)
        s.sendall(struct.pack('>Q', total_bytes))
        sent = 0
        t0 = time.time()
        with open(data_path, 'rb') as f:
            while True:
                b = f.read(4*1024*1024)
                if not b:
                    break
                s.sendall(b)
                sent += len(b)
                if sent % (512*1024*1024) == 0:
                    print(f'  sent {sent/1024/1024/1024:.2f} GiB in {time.time()-t0:.1f}s', flush=True)
        # Shutdown write half so server sees EOF after full length (protocol reads exact llen bytes, no EOF needed)
        resp = s.recv(64)
        print('RESPONSE FROM TABLET:', resp, flush=True)
        s.close()
        break
    except Exception as e:
        print(f'attempt {attempt}: {type(e).__name__} {e}', flush=True)
        time.sleep(5)
