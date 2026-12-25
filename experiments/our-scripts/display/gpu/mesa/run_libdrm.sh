export PATH=/usr/bin:/bin:/usr/sbin:/sbin
mount -o remount,rw / 2>/dev/null || true
initctl stop ui 2>/dev/null || true
sleep 1
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
pkill -9 frecon 2>/dev/null || true
sleep 2
chmod +x /usr/lib64/libdrm_setcrtc_bin
/usr/lib64/libdrm_setcrtc_bin
sleep 1
initctl start ui
sleep 5
grep -E "screen_manager" /var/log/ui/ui.LATEST | tail -n 8
