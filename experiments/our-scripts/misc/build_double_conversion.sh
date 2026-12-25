#!/bin/bash
set -e
SRC=/home/yeisu/chromaos-port/third_party_fetch/double-conversion
cd "$SRC"
ls double-conversion/*.cc
mkdir -p out_aarch64
for f in double-conversion/*.cc; do
  base=$(basename "$f" .cc)
  clang++ --target=aarch64-linux-gnu -march=armv8.2-a -stdlib=libc++ -I/usr/lib/llvm-19/include/c++/v1 \
    -fPIC -O2 -I. -c "$f" -o "out_aarch64/$base.o"
done
llvm-ar rcs out_aarch64/libdouble-conversion.a out_aarch64/*.o
ls -la out_aarch64/libdouble-conversion.a
cp out_aarch64/libdouble-conversion.a /home/yeisu/chromaos-port/aarch64-link/libdouble-conversion.a
echo DONE
