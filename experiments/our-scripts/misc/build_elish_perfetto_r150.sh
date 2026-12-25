set -euo pipefail

port=/home/yeisu/chromaos-port
src="$port/third_party_fetch/perfetto_r150_ca4508e8"
test "$(git -C "$src" rev-parse HEAD)" = ca4508e8f261cdaf3d5b48c9381a504b99b2669a
cd "$src"
mkdir -p out/elish-sdk/include/perfetto out/elish-sdk/lib out/elish-sdk/host-bin
sdk="$src/out/elish-sdk"
exec > >(tee "$sdk/build.log") 2>&1

printf '%s\n' '#!/bin/sh' 'exec /usr/bin/ninja -j4 "$@"' > "$sdk/host-bin/ninja"
chmod 0755 "$sdk/host-bin/ninja"
args='is_debug=false use_custom_libcxx=false is_hermetic_clang=false skip_buildtools_check=true'
args+=' enable_perfetto_zlib=false perfetto_use_pkgconfig=true perfetto_use_system_protobuf=true'
args+=' enable_perfetto_trace_processor_linenoise=false enable_perfetto_trace_processor_percentile=false'
args+=' enable_perfetto_llvm_demangle=false perfetto_use_system_sqlite=true'
args+=' enable_perfetto_trace_processor_mac_instruments=false enable_perfetto_etm_importer=false enable_perfetto_x64_cpu_opt=false'
args+=' perfetto_force_dcheck="off" enable_perfetto_watchdog=false enable_perfetto_sock_inotify=false'
args+=' extra_target_cflags="-fvisibility=default" extra_target_cxxflags="-fvisibility=default -frtti"'
PATH="$sdk/host-bin:$PATH" python3 tools/gen_amalgamated --system_buildtools --sdk cpp --keep --out elish-sdk-host --output "$sdk/include/perfetto/perfetto" --gn_args "$args"

plugin="$src/out/elish-sdk-host/protozero_plugin"
test -x "$plugin"
ln -sTfn "$plugin" "$sdk/host-bin/protozero_plugin"

clang++ --target=aarch64-linux-gnu -march=armv8.2-a -stdlib=libc++ -isystem /usr/lib/llvm-19/include/c++/v1 \
  -std=c++17 -O2 -fPIC -fstack-protector-strong -fvisibility=default -fvisibility-inlines-hidden \
  -frtti -fno-exceptions -DNDEBUG -DPERFETTO_ENABLE_LEGACY_TRACE_EVENTS=1 \
  -c "$sdk/include/perfetto/perfetto.cc" -o "$sdk/lib/perfetto-aarch64.o"
llvm-ar rcs "$sdk/lib/libperfetto_sdk.a" "$sdk/lib/perfetto-aarch64.o"
llvm-nm --defined-only --demangle "$sdk/lib/libperfetto_sdk.a" | awk '
  / T perfetto::internal::TrackEventInternal::GetTraceTime\(\)$/ {seen_time=1; print}
  / T protozero::Message::Reset\(protozero::ScatteredStreamWriter\*, protozero::MessageArena\*\)$/ {seen_reset=1; print}
  END {exit !(seen_time && seen_reset)}'
readelf -h "$sdk/lib/perfetto-aarch64.o"
sha256sum "$sdk/include/perfetto/perfetto.h" "$sdk/lib/libperfetto_sdk.a"
