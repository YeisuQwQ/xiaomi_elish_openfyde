export PATH=/usr/bin:/bin:/usr/sbin:/sbin
UL=$(readlink -f /var/log/ui/ui.LATEST)
# Find actual current chrome main log file
for f in $(ls -t /var/log/ui/ui.*); do
  if grep -q "screen_manager" "$f" 2>/dev/null || [ $(stat -c%s "$f") -gt 5000 ]; then
    echo "=== searching $f ==="
    grep -iE "ozone|drm|display|modeset|scanout|gbm|master|connector|screen_manager" "$f" | grep -v "Method call" | head -n 40
    break
  fi
done
echo "=== DRM fd holders ==="
for p in /proc/[0-9]*; do
  for fd in $(ls $p/fd 2>/dev/null); do
    tgt=$(readlink $p/fd/$fd 2>/dev/null)
    if [ "$tgt" = "/dev/dri/card0" ]; then
      echo "PID ${p#/proc/} ($(cat $p/comm)) holds card0 fd=$fd"
    fi
  done
done
