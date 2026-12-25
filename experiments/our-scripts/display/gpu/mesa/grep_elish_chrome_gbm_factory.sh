set -euo pipefail
bash /mnt/e/AI2/tmp/mount_elish_r150_build_volume.sh >/dev/null
s=/mnt/elish-r150-build/r150/chrome/src
cd "$s"
grep -rn 'GbmBackingFactory' ui/ozone gpu content components/viz 2>/dev/null | head -n 30
echo '---'
grep -rn 'GetSharedImageBackingFactory\|SharedImageBackingFactory' ui/ozone/platform/drm/gpu/gbm_surface_factory.cc ui/ozone/platform/drm/gpu/drm_gpu_util.cc gpu/ipc/service/gpu_init.cc 2>/dev/null | head -n 40
