export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cat > /usr/share/cros/init/ui-post-stop <<'EOF'
#!/bin/sh
exit 0
EOF
chmod 755 /usr/share/cros/init/ui-post-stop
pkill -9 -f ui-post-stop 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 2
initctl reload-configuration 2>/dev/null || true
initctl start ui 2>&1
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
initctl status ui
ps -eo pid,stat,comm | grep -E 'chrome|session_' | head -n 8
curl -s --max-time 3 http://127.0.0.1:9229/json | grep -E 'title|url' | head -n 6
