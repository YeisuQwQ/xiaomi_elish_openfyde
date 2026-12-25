set -euo pipefail
bash /mnt/e/AI2/tmp/mount_elish_r150_build_volume.sh >/dev/null
s=/mnt/elish-r150-build/r150/chrome/src
cd "$s"
grep -rn 'Gbm.*BackingFactory\|SharedImageBackingFactory.*Gbm\|GbmSurfaceFactory' ui/ozone/platform/drm gpu/ipc/service 2>/dev/null | head -n 30 || true
echo '--- shared_image_factory create ---'
grep -n 'Could not find SharedImageBackingFactory' -B 15 -A 5 gpu/command_buffer/service/shared_image/shared_image_factory.cc | head -n 40
