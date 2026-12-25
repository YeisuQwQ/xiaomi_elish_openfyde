set -euo pipefail

cd /home/yeisu/chromaos-port/platform2-build
baseline=out/aarch64/args.gn
output=out/aarch64-abi
args=$(<"$baseline")
if [[ $args == *external_cppflags* ]]; then
  printf '%s\n' 'Baseline already defines external_cppflags' >&2
  exit 1
fi
args+=$'\nexternal_cppflags = [ "-O2", "-UNDEBUG" ]\n'
gn gen "$output" --args="$args"
target=obj/libchrome/base/libbase-core.logging.o
ninja -C "$output" -t commands "$target" | awk '/ -c .*base\/logging[.]cc / && / -DNDEBUG .* -O2 -UNDEBUG / {print "Verified compile flag order: -DNDEBUG ... -O2 -UNDEBUG"; ok=1} END {exit !ok}'
ninja -C "$output" -j8 base-core 2>&1 | tee "$output/build.log"
readelf -h "$output/lib/libbase-core.so"
