set -euo pipefail

port=/home/yeisu/chromaos-port
src="$port/platform2-build-r150"
sdk="$port/third_party_fetch/perfetto_r150_ca4508e8/out/elish-sdk"
test -s "$sdk/include/perfetto/perfetto.h"
test -s "$sdk/lib/libperfetto_sdk.a"
test -x "$sdk/host-bin/protozero_plugin"
cd "$src"

output=out/aarch64
mkdir -p "$output"
cp args.gn "$output/args.gn"
gn gen "$output"
target=obj/libchrome/base/libbase-core.logging.o
ninja -C "$output" -t commands "$target" | awk '/ -c .*base\/logging[.]cc / && / -march=armv8[.]2-a .* -DNDEBUG .* -O2 -UNDEBUG / && /perfetto_r150_ca4508e8\/out\/elish-sdk\/include/ {print "Verified ARMv8.2-A, optimized non-NDEBUG logging, and R150 Perfetto headers"; ok=1} END {exit !ok}'
ninja -C "$output" -j8 base-core 2>&1 | tee "$output/build.log"

lib="$output/lib/libbase-core.so"
readelf -h "$lib"
readelf -dW "$lib"
llvm-nm -D --defined-only "$lib" | awk '
  / _ZN7logging40BaseInitLoggingImpl_built_without_NDEBUGE/ {logging=1; print}
  / _ZN4base28LoadNativeLibraryWithOptionsE/ {loader=1; print}
  / _ZN4base9HexEncodeEPKvm$/ {hex=1; print}
  / _ZN8perfetto8internal18TrackEventInternal12GetTraceTimeEv$/ {time=1; print}
  / _ZN9protozero7Message5ResetEPNS_21ScatteredStreamWriterEPNS_12MessageArenaE$/ {reset=1; print}
  END {exit !(logging && loader && hex && time && reset)}'
sha256sum "$lib"
