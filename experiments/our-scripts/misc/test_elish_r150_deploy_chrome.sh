set -euo pipefail
base=/mnt/elish-r150-build/r150
source="$base/chrome/src"
out="$source/out_arm64-generic/Release"
llvm="$source/third_party/llvm-build/Release+Asserts/bin"
work=$(mktemp -d "$base/tmp/deploy-test.XXXXXXXX")
stage="$work/stage"
mkdir "$stage"
cd "$source"
gn_args=$(cat "$out/args.gn")
export PATH="$llvm:$base/depot_tools:$PATH"
export LC_ALL=C
set +e
"$source/third_party/chromite/bin/deploy_chrome" --board=arm64-generic --build-dir="$out" --gn-args="$gn_args" --nostrip --staging-dir="$stage" --staging-flags= --staging-only --strip-bin="$llvm/llvm-strip" --strip-flags= --verbose --sloppy > "$work/deploy.log" 2>&1
rc=$?
set -e
printf 'exit=%s\n' "$rc"
tail -n 30 "$work/deploy.log"
printf 'staged files:\n'
find "$stage" -type f | head -n 20
rm -rf -- "$work"
exit "$rc"
