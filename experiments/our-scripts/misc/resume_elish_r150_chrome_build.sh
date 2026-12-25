set -euo pipefail
bash /mnt/e/AI2/tmp/mount_elish_r150_build_volume.sh >/dev/null
base=/mnt/elish-r150-build/r150
source="$base/chrome/src"
out="$source/out_arm64-generic/Release"
ninja="$source/third_party/ninja/ninja"
cd "$source"
exec 9>"$base/chrome-build.lock"
flock -n 9
available=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
((available > 8 * 1024 * 1024))
printf 'build start: %s\n' "$(date -Is)"
"$ninja" -C "$out" -j "${ELISH_CHROME_JOBS:-4}" chrome 2>&1 | tee "$base/logs/chrome-r150-build-isa-defaults.log"
test -s "$out/chrome"
readelf -h "$out/chrome"
sha256sum "$out/chrome"
printf 'build end: %s\n' "$(date -Is)"
