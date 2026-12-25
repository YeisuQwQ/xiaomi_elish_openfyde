set -euo pipefail
base=/mnt/elish-r150-build/r150
source="$base/chrome/src"
out="$source/out_arm64-generic/Release"
llvm="$source/third_party/llvm-build/Release+Asserts/bin"
cd "$source"
for a in 0x151f85c 0x1520284; do
    printf '=== %s ===\n' "$a"
    start=$(printf '0x%x' $((a - 64)))
    stop=$(printf '0x%x' $((a + 64)))
    "$llvm/llvm-objdump" -d --start-address="$start" --stop-address="$stop" "$out/chrome" | tail -n +7
    "$llvm/llvm-symbolizer" --obj="$out/chrome" "$a" 2>/dev/null || true
    "$llvm/llvm-nm" -n "$out/chrome" 2>/dev/null | awk -v a="$((a))" 'BEGIN{best=""} {addr=strtonum("0x"$1); if (addr<=a) {last=$0} else {print last; exit}}' || true
done
