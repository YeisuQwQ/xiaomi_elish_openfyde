set -euo pipefail
base=/mnt/elish-r150-build/r150
source="$base/chrome/src"
out="$source/out_arm64-generic/Release"
llvm="$source/third_party/llvm-build/Release+Asserts/bin"
cd "$source"
printf '%s\n' '--- ELF header ---'
"$llvm/llvm-readelf" -h "$out/chrome" | grep -E 'Class:|Machine:|Type:'
printf '%s\n' '--- dynamic section ---'
"$llvm/llvm-readelf" -d "$out/chrome" | grep -E 'NEEDED|RPATH|RUNPATH|SONAME' | sed 's/^ *//'
printf '%s\n' '--- output files ---'
ls -ld "$out/resources" "$out/resources/chromeos" "$out/locales" 2>&1 || true
ls "$out/resources" 2>/dev/null | head -n 20 || true
ls "$out" | grep -E '\.(pak|bin|dat|png)$' | sort | head -n 40
printf '%s\n' '--- debug info / sections ---'
"$llvm/llvm-readelf" -S "$out/chrome" | grep -E '\.text|\.symtab|\.debug_info|\.dynsym' | head -n 12
printf '%s\n' '--- sha256 ---'
sha256sum "$out/chrome"
