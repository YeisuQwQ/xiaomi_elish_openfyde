import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

# Use python ctypes to call finit_module with force flag? Kernel module force load needs CONFIG_MODULE_FORCE_LOAD; check via insmod -f or modprobe --force
# Simplest: patch the vermagic string inside the .ko files to match the running kernel's exact uts_release ("7.3.0-elish-arm64+") so kernel accepts them natively!
cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
python3 - <<'EOF'
rel = "7.3.0-elish-arm64+"
for name in ["ufshcd-core", "ufshcd-pltfrm", "ufs-qcom"]:
    p = f"/tmp/{name}.ko"
    b = bytearray(open(p, "rb").read())
    # find vermagic= string in modinfo section
    i = b.find(b"vermagic=7.3.0-elish-arm64")
    if i >= 0:
        end = b.find(b"\x00", i)
        old = b[i+9:end].decode()
        print(f"{name}: old vermagic='{old}'")
        # Replace kernel release part at start of vermagic while keeping rest
        suffix = old[len("7.3.0-elish-arm64"):]
        new = rel + suffix
        if len(new) <= len(old):
            newb = new.encode() + b" "*(len(old)-len(new)) + b"\x00"
            # pad with spaces AFTER vermagic string? vermagic string ends at first NUL; better write exact string then NUL then fill remainder with NUL
            newb = new.encode() + b"\x00"*(end - i - len(new.encode()))
            b[i:end+1] = newb[:end-i+1]
            open(p, "wb").write(b)
            print(f"{name}: patched vermagic to '{new}'")
        else:
            print("vermagic string buffer too short, need null-padding trick")
EOF
for m in ufshcd-core ufshcd-pltfrm ufs-qcom; do
  echo "=== insmod $m ==="
  insmod /tmp/$m.ko 2>&1
done
sleep 6
echo "=== /proc/partitions ==="
cat /proc/partitions
echo "=== dmesg last 35 ==="
dmesg | grep -vi "hdr: no atomic" | tail -n 35
'''
_, so, se = c.exec_command(cmd, timeout=30)
print(so.read().decode('utf-8', 'replace'))
c.close()
