#!/bin/bash
set -e
cd /home/yeisu/chromaos-port/third_party_fetch/double-conversion
for f in double-conversion/*.cc; do
  b=$(basename "$f" .cc)
  clang++ --target=aarch64-linux-gnu -march=armv8.2-a -stdlib=libc++ -I/usr/lib/llvm-19/include/c++/v1 \
    -fPIC -O2 -fno-exceptions -fno-unwind-tables -fno-asynchronous-unwind-tables -I. \
    -c "$f" -o "out_aarch64/$b.o"
done
llvm-ar rcs out_aarch64/libdouble-conversion.a out_aarch64/*.o
cp out_aarch64/libdouble-conversion.a /home/yeisu/chromaos-port/aarch64-link/libdouble-conversion.a
echo DC_REBUILT
