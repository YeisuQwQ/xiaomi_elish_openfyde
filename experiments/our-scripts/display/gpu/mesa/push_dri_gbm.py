import subprocess as s

p = '/home/yeisu/chromaos-port/gpu-usermode-r150/build-mesa/src/gbm/backends/dri/dri_gbm.so'
ssh_base = ['ssh', '-i', r'E:\AI2\tmp\elish-key\id_ed25519', '-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=NUL', 'root@10.77.0.1']
data = s.run(['wsl.exe', '-d', 'Debian', '--', 'cat', p], capture_output=True, timeout=30).stdout
print('read bytes', len(data), 'has print?', b'GBM_IMPORT_RAW' in data)

r = s.run(ssh_base + ['export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat > /usr/lib64/gbm/dri_gbm.so.new && cp /usr/lib64/gbm/dri_gbm.so.new /usr/lib64/gbm/dri_gbm.so && sync'], input=data, capture_output=True, timeout=60)
print('push rc', r.returncode, r.stderr.decode('utf-8', 'replace')[:200])

r2 = s.run(ssh_base + ['export PATH=/usr/bin:/bin:/usr/sbin:/sbin; GBM_BACKENDS_PATH=/usr/lib64/gbm LD_LIBRARY_PATH=/usr/lib64 /tmp/imp5505 2>&1'], capture_output=True, timeout=30)
print(r2.stdout.decode('utf-8', 'replace'))
