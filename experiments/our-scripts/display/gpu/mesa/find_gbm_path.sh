export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== libgbm in process maps ==="
for p in /proc/[0-9]*; do
  if [ -r "$p/maps" ]; then
    grep -h "libgbm" "$p/maps" 2>/dev/null
  fi
done | sort -u
echo "=== all libgbm files on rootfs ==="
find / -name "libgbm.so*" 2>/dev/null
