#!/bin/bash
set -e
OUT=/home/yeisu/chromaos-port/third_party_fetch/perfetto_v59/out_sdk
cd "$OUT"
cp /home/yeisu/chromaos-port/platform2-build/libchrome/third_party/perfetto/include/perfetto/perfetto.h ./perfetto.h
echo "compiling perfetto.cc for aarch64..."
clang++ --target=aarch64-linux-gnu -march=armv8.2-a -stdlib=libc++ -I/usr/lib/llvm-19/include/c++/v1 \
  -fPIC -O1 -DPERFETTO_ENABLE_LEGACY_TRACE_EVENTS=1 -DPERFETTO_TRACK_EVENT_NAMESPACE=base \
  -c perfetto.cc -o perfetto_aarch64.o 2>&1 | tail -20
llvm-ar rcs libperfetto_sdk_aarch64.a perfetto_aarch64.o
ls -la libperfetto_sdk_aarch64.a perfetto_aarch64.o
cp libperfetto_sdk_aarch64.a /home/yeisu/chromaos-port/aarch64-link/libperfetto_sdk.a
echo DONE
