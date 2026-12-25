set -euo pipefail
base=/mnt/elish-r150-build/r150
source="$base/chrome/src"
out="$source/out_arm64-generic/Release"
clang="$source/third_party/llvm-build/Release+Asserts/bin/clang"
cd "$source"
python3 -B /mnt/e/AI2/tmp/scan_elish_r150_rcpc.py "$clang" "$out/chrome" > "$base/logs/chrome-r150-rcpc-scan.json" 2> "$base/logs/chrome-r150-rcpc-scan.log"
cat "$base/logs/chrome-r150-rcpc-scan.log"
python3 - "$base/logs/chrome-r150-rcpc-scan.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
hits = data['files'][0]['hits']
print('RCpc hits:', {k: v['count'] for k, v in hits.items()})
raise SystemExit(1 if any(v['count'] for v in hits.values()) else 0)
PY
