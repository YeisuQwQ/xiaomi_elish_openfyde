set -euo pipefail
bash /mnt/e/AI2/tmp/mount_elish_r150_build_volume.sh
base=/mnt/elish-r150-build/r150
source="$base/chrome/src"
out="$source/out_arm64-generic/Release"
ninja="$source/third_party/ninja/ninja"
clang="$source/third_party/llvm-build/Release+Asserts/bin/clang"
cd "$source"
python3 -B /mnt/e/AI2/tmp/check_elish_r150_chrome_isa.py "$ninja" "$clang" "$out" "$base/logs/chrome-r150-isa-defaults.json"
