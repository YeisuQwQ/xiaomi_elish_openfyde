set -euo pipefail
bash /mnt/e/AI2/tmp/mount_elish_r150_build_volume.sh >/dev/null
s=/mnt/elish-r150-build/r150/chrome/src
cd "$s"
grep -rn 'GbmBackingFactory\|GbmSurfaceBacking\|Gbm.*Backing' gpu/ipc/service content/gpu components/viz/service/gl 2>/dev/null | head -n 30 || true
echo '--- factories_ push ---'
grep -n 'factories_.push_back\|factories_.emplace_back' gpu/command_buffer/service/shared_image/shared_image_factory.cc | head -n 40
