set -euo pipefail

volume=/mnt/elish-r150-build
base="$volume/r150"
chrome="$base/chrome"
source="$chrome/src"
depot="$base/depot_tools"
depot_pin=f4fadaf6a5ba1bced9d3d9021060667b563bf583
pinsource=ecc01deb9f16701663d9e1874aeca96216406b5b
origin=https://chromium.googlesource.com/chromium/src.git
depot_repo=https://chromium.googlesource.com/chromium/tools/depot_tools.git
tools=$(dirname "$(realpath "$0")")
[[ "$(findmnt -n -o UUID --mountpoint "$volume")" == 8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2 ]]
[[ "$(realpath -e -- "$source")" == "$source" && "$(git -C "$source" rev-parse HEAD)" == "$pinsource" ]]
exec 9>"$base/chrome-fetch.lock"
flock -n 9
export GIT_TERMINAL_PROMPT=0 DEPOT_TOOLS_UPDATE=0 DEPOT_TOOLS_METRICS=0
export XDG_CACHE_HOME="$base/cache/xdg" XDG_CONFIG_HOME="$base/cache/config" XDG_STATE_HOME="$base/cache/state"
export CIPD_CACHE_DIR="$base/cache/cipd" TMPDIR="$base/tmp" GIT_CACHE_PATH="$base/cache/git"
mkdir -p "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_STATE_HOME" "$CIPD_CACHE_DIR" "$TMPDIR" "$GIT_CACHE_PATH"

if [[ ! -e "$depot" ]]; then
    mkdir "$depot"
    git -C "$depot" init -q
fi
if ! git -C "$depot" rev-parse --verify HEAD >/dev/null 2>&1; then
    git -C "$depot" -c http.lowSpeedLimit=1024 -c http.lowSpeedTime=90 fetch --depth=1 --no-tags "$depot_repo" "$depot_pin"
    git -C "$depot" switch --detach "$depot_pin"
fi
[[ "$(realpath -e -- "$depot")" == "$depot" && "$(git -C "$depot" rev-parse HEAD)" == "$depot_pin" ]]
export PATH="$depot:$PATH"

cd "$chrome"
if [[ ! -e .gclient ]]; then
    python3 - "$origin" "$GIT_CACHE_PATH" <<'PY'
import sys
from pathlib import Path

text = 'solutions = ' + repr([{'name': 'src', 'url': sys.argv[1], 'managed': False, 'custom_deps': {},
                              'custom_vars': {'checkout_src_internal': False}}]) + '\n'
text += "target_os = ['chromeos']\ncache_dir = " + repr(sys.argv[2]) + '\n'
with Path('.gclient').open('x', encoding='utf-8') as stream:
    stream.write(text)
PY
fi
python3 - "$origin" "$GIT_CACHE_PATH" <<'PY'
import ast
import sys
from pathlib import Path

items = ast.parse(Path('.gclient').read_text(), mode='exec')
assert all(isinstance(item, ast.Assign) and len(item.targets) == 1 and isinstance(item.targets[0], ast.Name) for item in items.body)
config = {item.targets[0].id: ast.literal_eval(item.value) for item in items.body}
assert config == {'solutions': [{'name': 'src', 'url': sys.argv[1], 'managed': False, 'custom_deps': {},
                                'custom_vars': {'checkout_src_internal': False}}],
                  'target_os': ['chromeos'], 'cache_dir': sys.argv[2]}, config
PY

if [[ -s "$source/ash/BUILD.gn" && -d "$chrome/.src-sparse-backup/.git" ]]; then
    git -C "$source" remote set-url origin "$origin"
    git -C "$source" config --local core.sparseCheckout false
    git -C "$source" config --local core.sparseCheckoutCone false
    git -C "$source" config --worktree core.sparseCheckout false
    git -C "$source" config --worktree core.sparseCheckoutCone false
    [[ "$(git -C "$source" config --bool core.sparseCheckout)" == false ]]
elif [[ "$(git -C "$source" config --bool core.sparseCheckout || true)" == true ]]; then
    [[ -z "$(GIT_NO_LAZY_FETCH=1 git -C "$source" status --porcelain=v1)" ]]
    if [[ $# == 1 ]]; then
        tree=$(realpath -e -- "$1/src")
        [[ "$tree" == "$base/chromium-snapshot."*/src && -s "$tree/../PINNED-SOURCE-TREE" ]]
    else
        (($# == 0))
        local_transport=0
        for endpoint in "https://chromium.googlesource.com/chromium/src.git/+archive/$pinsource.tar.gz" \
                        "https://codeload.github.com/chromium/chromium/tar.gz/$pinsource"; do
            verified=$(mktemp -d "$base/chromium-snapshot.XXXXXXXX")
            mkdir "$verified/src"
            snapshot_args=()
            if [[ "$endpoint" == https://chromium.googlesource.com/* ]]; then snapshot_args+=(--gitiles); fi
            if curl -fL --connect-timeout 15 --speed-limit 1024 --speed-time 120 --max-time 3600 --no-progress-meter "$endpoint" \
                | python3 "$tools/materialize_elish_r150_chromium.py" --working-tree "$verified/src" "${snapshot_args[@]}" \
                | tee -a "$base/logs/chromium-snapshot.log"; then
                local_transport=1
                break
            fi
        done
        [[ "$local_transport" == 1 ]]
        tree="$verified/src"
    fi
    [[ -s "$tree/ash/BUILD.gn" && -s "$tree/chrome/BUILD.gn" ]]
    [[ -d "$source/.git" && ! -L "$source/.git" && ! -e "$tree/.git" ]]
    mv -nT -- "$tree" "$chrome/.src-pinned-staging"
    [[ ! -e "$tree" && -d "$chrome/.src-pinned-staging" ]]
    tree="$chrome/.src-pinned-staging"
    mv -nT -- "$source" "$chrome/.src-sparse-backup"
    [[ ! -e "$source" && -d "$chrome/.src-sparse-backup/.git" ]]
    mv -nT -- "$tree" "$source"
    [[ ! -e "$tree" && -d "$source" ]]
    cp -a -- "$chrome/.src-sparse-backup/.git" "$source/.git"
    git -C "$source" remote set-url origin "$origin"
    git -C "$source" config --local core.sparseCheckout false
    git -C "$source" config --local core.sparseCheckoutCone false
    git -C "$source" config --worktree core.sparseCheckout false
    git -C "$source" config --worktree core.sparseCheckoutCone false
    [[ "$(git -C "$source" config --bool core.sparseCheckout)" == false ]]
fi
[[ "$(git -C "$source" remote get-url origin)" == "$origin" && "$(git -C "$source" rev-parse HEAD)" == "$pinsource" ]]
test -s "$source/chrome/BUILD.gn"
test -s "$source/ash/BUILD.gn"
if [[ ! -f "$base/CHROMIUM-GIT-VERIFIED" ]]; then
    python3 "$tools/record_elish_r150_chromium_git.py"
fi
printf 'Chromium and Ash source trees materialized at %s\n' "$pinsource"

export GIT_CONFIG_COUNT=3
export GIT_CONFIG_KEY_0=http.lowSpeedLimit GIT_CONFIG_VALUE_0=1024
export GIT_CONFIG_KEY_1=http.lowSpeedTime GIT_CONFIG_VALUE_1=120
export GIT_CONFIG_KEY_2=protocol.version GIT_CONFIG_VALUE_2=2
gclient sync --no-history --nohooks --jobs 6 2>&1 | tee "$base/logs/gclient-sync.log"
[[ "$(git -C "$source" rev-parse HEAD)" == "$pinsource" ]]
[[ "$(git -C "$source/third_party/chromite" rev-parse HEAD)" == 308a7935ee31216cadbe868b496f9321902336d8 ]]
gclient runhooks 2>&1 | tee "$base/logs/gclient-runhooks.log"
test -x "$source/third_party/llvm-build/Release+Asserts/bin/clang"
test -x "$source/third_party/chromite/bin/cros"
test -x "$source/buildtools/linux64/gn"
printf '%s\n' "$pinsource" > "$base/CHROMIUM-DEPS-VERIFIED"
if [[ "${ELISH_AFTER_SYNC:-}" == build ]]; then
    exec bash "$tools/build_elish_r150_chrome.sh" build
fi
