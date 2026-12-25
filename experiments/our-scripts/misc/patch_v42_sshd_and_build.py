from pathlib import Path
import subprocess as s

p = Path('/mnt/e/AI2/tmp/build_v42_clean_guest.py')
src = p.read_text()

# Add sshd start + /run/sshd dir + host keys in pre-desktop.sh right after dbus start and before/after everything:
anchor = '# Ensure dbus & mojo still running after chromeos_startup'
ssh_block = '''# Ensure /run/sshd exists and start sshd via native Upstart (and direct fallback) so remote SSH ALWAYS works
mkdir -p /run/sshd /var/run/sshd
chmod 0755 /run/sshd /var/run/sshd 2>/dev/null || true
[ -f /etc/ssh/ssh_host_ed25519_key ] || ssh-keygen -A 2>/dev/null || true
initctl start sshd 2>&1 || true
sleep 2
if ! pgrep -x sshd >/dev/null 2>&1; then
  /usr/sbin/sshd -p 22 2>/dev/null || true
fi

''' + anchor
assert anchor in src, 'mojo anchor missing'
src = src.replace(anchor, ssh_block, 1)

# Also ensure cryptohomed.conf keep manual start (`start on manual-cryptohome-start`) which is already set by run_build_v42_clean_guest.py
p.write_text(src)
print('Updated v42 build script with explicit sshd startup')
s.run(['python3', '-u', '-B', str(p)], check=True, timeout=900)
