set -euo pipefail
bash /mnt/e/AI2/tmp/mount_elish_r150_build_volume.sh >/dev/null
s=/mnt/elish-r150-build/r150/chrome/src
cd "$s"
grep -rn 'VizBufferQueue' components/viz ui/ozone content/browser/compositor gpu 2>/dev/null | head -n 20 || true
echo '--- features around buffer queue ---'
grep -rn 'BufferQueue' components/viz/common/features.* components/viz/service/display/*.cc 2>/dev/null | head -n 30 || true
