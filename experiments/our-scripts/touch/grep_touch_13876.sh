export PATH=/usr/bin:/bin:/usr/sbin:/sbin
grep "13876" /var/log/ui/ui.LATEST | grep -iE "touch|evdev|input" | grep -v "Method call" | head -n 30
echo "=== event6 fd held by chrome? ==="
for fd in $(ls -l /proc/13876/fd 2>/dev/null | grep "input/event"); do echo "$fd"; done
