set -euo pipefail
base=/mnt/elish-r150-build/r150
source="$base/chrome/src"
clang="$source/third_party/llvm-build/Release+Asserts/bin/clang"
lab=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-mojo-ftstxpzz
work=$(mktemp -d /home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/rcpc-orig.XXXXXXXX)
debugfs -R "dump /opt/google/chrome/chrome $work/chrome" "$lab/instrumented-rootfs.img" >/dev/null 2>&1
ls -l "$work/chrome"
python3 -B /mnt/e/AI2/tmp/scan_elish_r150_rcpc.py "$clang" "$work/chrome" > "$work/scan.json"
python3 - "$work/scan.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
hits = data['files'][0]['hits']
print('original Chrome hits:', {k: (v['count'], v['examples'][:3]) for k, v in hits.items()})
PY
rm -rf -- "$work"
