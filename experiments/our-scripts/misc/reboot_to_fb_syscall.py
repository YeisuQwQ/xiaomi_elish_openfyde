import paramiko, time, subprocess

try:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)
    sftp = c.open_sftp()
    sftp.put(r'E:\AI2\tmp\reboot_to_fb_bin', '/tmp/rfb_now')
    sftp.chmod('/tmp/rfb_now', 0o755)
    sftp.close()
    try:
        c.exec_command('nohup /tmp/rfb_now >/dev/null 2>&1 &', timeout=3)
    except Exception:
        pass
    c.close()
    print('Sent reboot helper via SSH', flush=True)
except Exception as e:
    print('SSH err:', e, flush=True)

fb = r'platform-tools\fastboot.exe'
for i in range(15):
    time.sleep(2)
    o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
    if 'fastboot' in o:
        print('In Fastboot!', flush=True)
        break
