import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', port=22, username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)

def run(cmd, t=25):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace')

# Start an independent wpa_supplicant instance bound to wlan0 with a control socket so wpa_cli can scan & connect directly.
# Note: existing wpasupplicant via initctl listens on D-Bus (-u) without ctrl socket; stop just it? If we stop it, shill might notice.
# Better: check if shill actually has a wifi device object at /device/1 or /device/2 by listing D-Bus object tree via ls? Use busctl? Check tools:
cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ip link show wlan0
# Check if wpa_supplicant created wlan0 socket in /run/wpa_supplicant
ls -la /run/wpa_supplicant/ 2>/dev/null

# Query dbus for fi.w1.wpa_supplicant1 Interfaces via GetAll or Get value='*':
dbus-send --system --print-reply --dest=fi.w1.wpa_supplicant1 /fi/w1/wpa_supplicant1 org.freedesktop.DBus.Properties.Get string:fi.w1.wpa_supplicant1 string:Interfaces 2>&1 | head -n 10
# Try property interface introspect on /fi/w1/wpa_supplicant1:
dbus-send --system --print-reply --dest=fi.w1.wpa_supplicant1 /fi/w1/wpa_supplicant1 org.freedesktop.DBus.Introspectable.Introspect 2>&1 | head -n 20
'''
print(run(cmd))
c.close()
