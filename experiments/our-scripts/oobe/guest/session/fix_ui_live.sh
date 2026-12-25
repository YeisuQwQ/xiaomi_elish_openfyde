#!/bin/bash
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "--- jobs using frecon ---"
grep -l "frecon" /etc/init/*.conf 2>/dev/null
for j in $(grep -l "frecon" /etc/init/*.conf 2>/dev/null); do
  name=$(basename "$j" .conf)
  echo "stop $name"
  initctl stop "$name" 2>/dev/null || true
done
pkill -9 frecon 2>/dev/null || true
sleep 1
echo "frecon remaining: $(pgrep -c frecon 2>/dev/null || echo 0)"

stop ui 2>/dev/null || true
sleep 1
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 1
rm -f /var/log/ui/ui.LATEST
start ui
for i in 1 2 3 4 5 6; do
  sleep 2
  echo "T+$((i*2))s chrome procs:"
  ps -eo pid,stat,comm | grep -E 'chrome|session_' | head -n 10
done
echo "=== ui.LATEST tail ==="
tail -n 45 /var/log/ui/ui.LATEST | grep -vE 'Attestation|dbus/' || true
echo "=== latest SEGV in dmesg (after t=140s) ==="
dmesg | grep -E "ELISH_SEGV|mmap failed" | tail -n 8
