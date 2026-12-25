export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Check what Local State says about oobe and login
cat /home/chronos/Local\ State 2>/dev/null | head -c 3000
echo ""
echo "=== search session_manager strings for oobe_completed / Local State key ==="
grep -a -o -E "[a-z_.-]*oobe[a-z_.-]*" /sbin/session_manager | sort -u | head -n 30
grep -a -o -E "oobe[a-z_.]*" /opt/google/chrome/chrome | grep -E "^oobe\." | sort -u | head -n 30
