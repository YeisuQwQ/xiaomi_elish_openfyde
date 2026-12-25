export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Restore normal startup job to start dbus (don't run clobber/cryptohome TPM wipe!)
cat > /etc/init/startup.conf <<'EOF'
description "startup (RAM mode, D-Bus + boot-services)"
author "elish"
start on started pre-startup
exec /sbin/ramos-prep-dirs.sh
EOF
# Use emit startup manually after prep dirs and starting dbus directly:
/sbin/ramos-prep-dirs.sh
initctl emit startup 2>/dev/null || true
initctl start dbus 2>&1 || true
sleep 3
initctl status dbus
initctl start boot-services 2>&1 || true
sleep 5
initctl status shill
initctl start cryptohomed 2>&1 || true
sleep 4
initctl status cryptohomed

# Stop frecon then start ui
pkill -9 frecon 2>/dev/null || true
initctl stop ui 2>/dev/null || true
sleep 1
initctl start ui 2>&1 || true
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
initctl status ui
initctl status elish-ts-bridge
ps -eo pid,stat,comm | grep -E 'chrome|session_' | head -n 8
curl -s --max-time 4 http://127.0.0.1:9229/json | grep -E '"title"|"url"' | head -n 8
