export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== session_manager / chrome flags for oobe/guest/bypass/login ==="
grep -a -o -E -- "--[a-z][a-z0-9-]{2,50}" /sbin/session_manager | grep -iE "oobe|guest|bypass|login|skip|user|session|local" | sort -u | head -n 50
echo "=== chrome switches related to oobe skip ==="
grep -a -o -E -- "--[a-z][a-z0-9-]{2,50}" /opt/google/chrome/chrome | grep -iE "oobe|wizard|skip-first|guest-session|login-manager|bypass" | sort -u | head -n 50
