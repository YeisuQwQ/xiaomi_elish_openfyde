export PATH=/usr/bin:/bin:/usr/sbin:/sbin
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
echo "=== active planes and fb info ==="
cat /sys/kernel/debug/dri/0/state | grep -E "plane\[|crtc=|fb=|allocated by|format=|size=|rotation="
echo "=== dmesg last dsi/dpu/drm commits/errors ==="
dmesg | grep -iE "dpu|dsi|drm|error|fail|timeout" | grep -v "remoteproc\|nvt\|tpm_managerd" | tail -n 40
