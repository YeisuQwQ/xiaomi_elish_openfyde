from pathlib import Path
import subprocess as s

src = Path('/mnt/e/AI2/tmp/build_v40_ready.py').read_text()

# Mod 1: Mount 2.5GB ext4 over /mnt/stateful_partition BEFORE chromeos_startup (which mounts unencrypted android inside it, so mounting loop over it BEFORE chromeos_startup is clean and leaves plenty free space!)
anchor_cs = '# Run chromeos_startup ONCE to create /run/chromeos-config and other session_manager prerequisites'
insert_statefs = '''# Mount 2.5GB ext4 over /mnt/stateful_partition before chromeos_startup so low disk space protection never triggers
mkdir -p /mnt/stateful_partition
if ! mount | grep -q " /mnt/stateful_partition "; then
  dd if=/dev/zero of=/dev/shm/stateful2g.img bs=1M count=2500 status=none
  mkfs.ext4 -F -q /dev/shm/stateful2g.img
  mount -o loop /dev/shm/stateful2g.img /mnt/stateful_partition
fi
mkdir -p /mnt/stateful_partition/var /mnt/stateful_partition/home /mnt/stateful_partition/unencrypted
chown chronos:chronos /mnt/stateful_partition 2>/dev/null || true
df -h /mnt/stateful_partition

''' + anchor_cs
assert anchor_cs in src, 'chromeos_startup anchor not found'
src = src.replace(anchor_cs, insert_statefs, 1)

# Mod 2: Replace mnt_chrome manual bind block with clean unmounted plain file so session_manager (started via native Upstart, NO minijail -i) creates the namespace in the shared namespace visible to cryptohomed!
old_mnt_block_start = src.index('# Ensure mnt_chrome is namespace mountpoint')
old_mnt_block_end = src.index('restorecon -RF /run/namespaces')
clean_mnt_block = '''# Leave /run/namespaces/mnt_chrome as plain writable file (session_manager creates its own namespace and bind-mounts it here in shared namespace, which cryptohomed can then enter!)
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
rm -f /run/namespaces/mnt_chrome
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

'''
src = src[:old_mnt_block_start] + clean_mnt_block + src[old_mnt_block_end:]

# Mod 3: Do NOT stop powerd after 15s (keep powerd running so powerd-dependent features don't crash; brightness loop keeps screen max)
src = src.replace('initctl stop powerd 2>/dev/null || true\nwhile true:', 'while true:\n', 1)
src = src.replace('initctl stop powerd 2>/dev/null || true', 'true # keep powerd running', 1)

# Ensure pre-desktop job is named uniquely so it does NOT collide with other jobs, and ensure SSH starts via standard boot-services (do NOT disable any system service except ui/wparsupplicant/shill manual start which master handles)
# Also make sure cryptohomed.conf starts on manual only so ONLY master starts it once (prevent auto-start before /home/.shadow/stateful setup)!
# Find where cryptohomed.conf start on is set in script: `c_out.append('start on started boot-services')`
src = src.replace("c_out.append('start on started boot-services')", "c_out.append('start on manual-cryptohome-start')")

# Output to E: drive ram-fydeos-gpt.raw.gz (script already writes to d/'ram-fydeos-gpt.raw.gz', check bottom lines)
bottom = src[-1800:]
Path('/mnt/e/AI2/tmp/inspect_v40_bottom.txt').write_text(bottom)

out_py = Path('/mnt/e/AI2/tmp/build_v42_clean_guest.py')
out_py.write_text(src)
print('Wrote modified build script to /mnt/e/AI2/tmp/build_v42_clean_guest.py')
print('Last 1200 chars of script:\n', src[-1200:])
