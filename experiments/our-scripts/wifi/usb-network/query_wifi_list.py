import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== shill exported object paths (find via Manager interface name introspection or bus names) ==="
# On ChromeOS, shill Manager path is /org/chromium/flimflam or /; let's check all D-Bus object paths owned by shill via 'busctl tree' if available or python
which busctl gdbus 2>/dev/null
python3 - <<'EOF'
import dbus
bus = dbus.SystemBus()
# Find owner of org.chromium.flimflam
owner = bus.get_name_owner('org.chromium.flimflam')
print('shill bus owner:', owner)
# Introspect root and recursively find Manager interface
seen = 0
def walk(path, depth=0):
    global seen
    if depth > 5 or seen > 60:
        return
    seen += 1
    try:
        obj = bus.get_object('org.chromium.flimflam', path, introspect=False)
        proxy = obj.Get('org.freedesktop.DBus.Introspectable', '', dbus_interface='org.freedesktop.DBus.Properties') if False else None
        from xml.etree import ElementTree as ET
        xml = bus.get_object('org.chromium.flimflam', path).Introspect(dbus_interface='org.freedesktop.DBus.Introspectable')
        root = ET.fromstring(xml)
        for iface in root.findall('interface'):
            name = iface.attrib.get('name', '')
            if 'Manager' in name or 'flimflam' in name and 'Device' in name:
                print('OBJ', path, 'iface', name)
            for p in iface.findall('property'):
                if p.attrib.get('name') in ('Technologies', 'Devices', 'Services', 'EnabledTechnologies', 'Type'):
                    try:
                        val = obj.Get(iface.attrib['name'], p.attrib['name'], dbus_interface='org.freedesktop.DBus.Properties')
                        print('   PROP', p.attrib['name'], '=', list(val) if isinstance(val, (list, tuple)) and len(str(val))<300 else str(val)[:120])
                    except Exception as e:
                        pass
        for node in root.findall('node'):
            sub = (path.rstrip('/') + '/' + node.attrib['name']) if path != '/' else '/' + node.attrib['name']
            walk(sub, depth+1)
    except Exception as e:
        pass
walk('/')
EOF
'''
_, so, se = c.exec_command(cmd, timeout=25)
print(so.read().decode('utf-8', 'replace'))
err = se.read().decode('utf-8', 'replace')
if err:
    print('ERR:', err[:300])
c.close()
