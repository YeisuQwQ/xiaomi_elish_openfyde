set -euo pipefail
base=/mnt/elish-r150-build/r150
source="$base/chrome/src"
clang="$source/third_party/llvm-build/Release+Asserts/bin/clang"
work=$(mktemp -d "$base/tmp/rcpc-scan.XXXXXXXX")
printf '%s\n' 'int f(const int *p) { int v; __asm__ volatile("ldapr %w0, [%1]" : "=r"(v) : "r"(p)); return v; }' 'int g(int *p) { __asm__ volatile("stlur %w0, [%1, #8]" :: "r"(0), "r"(p)); return 0; }' > "$work/probe.c"
"$clang" --target=aarch64-cros-linux-gnu -march=armv9-a -O2 -c "$work/probe.c" -o "$work/probe.o"
python3 -B /mnt/e/AI2/tmp/scan_elish_r150_rcpc.py "$clang" "$work/probe.o" > "$work/scan.json"
python3 - "$work/scan.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
hits = data['files'][0]['hits']
assert sum(v['count'] for v in hits.values()) >= 2, hits
print('scanner test passed:', {k: v['count'] for k, v in hits.items()})
PY
