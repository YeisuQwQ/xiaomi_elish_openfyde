set -euo pipefail
bash /mnt/e/AI2/tmp/mount_elish_r150_build_volume.sh
base=/mnt/elish-r150-build/r150
source="$base/chrome/src"
out="$source/out_arm64-generic/Release"
ninja="$source/third_party/ninja/ninja"
target='obj/third_party/xnnpack/f16-gemm_arch=armv8.2-a+fp16+dotprod/f16-gemm-1x16-minmax-asm-aarch64-neonfp16arith-ld64.o'
cd "$source"
"$ninja" -C "$out" -t commands "$target" > "$base/logs/chrome-r150-xnn-f16-gemm-command.log"
python3 - "$base/logs/chrome-r150-xnn-f16-gemm-command.log" <<'PY'
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_bytes()
print('bytes:', len(text))
for i, line in enumerate(text.splitlines()):
    print(i, len(line))
    print(repr(line[:400]))
    print(repr(line[-400:]))
PY
