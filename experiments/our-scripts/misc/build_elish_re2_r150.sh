set -euo pipefail

port=/home/yeisu/chromaos-port
src="$port/third_party_fetch/re2_r150"
ref="$port/xiaomi-elish-linux/build/fw-work/rootfs"
out="$port/platform2-build-r150"
archive="$port/third_party_fetch/re2-2023-09-01.tar.gz"
checksum=2cc5258a90238b4ab1a197812b25fa8de441f628283c21adf57ea8209869a16e59a3f47b7766cc645abaaacd397b72a4dc0cb5b7d211b2ec741a0ca945c136aa
if [[ ! -e "$archive" ]]; then
  partial=$(mktemp "${archive}.XXXXXX")
  curl --fail --show-error --silent --location --max-time 45 https://codeload.github.com/google/re2/tar.gz/refs/tags/2023-09-01 -o "$partial"
  printf '%s  %s\n' "$checksum" "$partial" | sha512sum -c -
  mv -n -- "$partial" "$archive"
fi
printf '%s  %s\n' "$checksum" "$archive" | sha512sum -c -
if [[ ! -e "$src" ]]; then
  mkdir "$src"
  tar -xzf "$archive" --strip-components=1 -C "$src"
fi

compiler='clang++ --target=aarch64-linux-gnu -march=armv8.2-a -stdlib=libc++ -isystem /usr/lib/llvm-19/include/c++/v1'
absl="$ref/usr/lib64/libabseil_dll.so.2401.0.0"
test -s "$absl"
make -C "$src" -j6 shared SONAME=11 CXX="$compiler" \
  CCABSL="-isystem $port/abseil-cpp -DABSL_CONSUME_DLL" LDABSL="$absl" \
  CXXFLAGS='-std=c++17 -O2 -fvisibility-inlines-hidden -fstack-protector-strong' \
  LDFLAGS="-fuse-ld=lld -L$port/aarch64-link -lc++abi -Wl,-z,defs,-z,relro,-z,now,-Bsymbolic-non-weak"

lib="$src/obj/so/libre2.so.11"
mkdir -p "$out/staging-re2"
llvm-strip -o "$out/staging-re2/libre2.so.11" "$lib"
readelf -h -dW "$out/staging-re2/libre2.so.11"
sha256sum "$out/staging-re2/libre2.so.11"
