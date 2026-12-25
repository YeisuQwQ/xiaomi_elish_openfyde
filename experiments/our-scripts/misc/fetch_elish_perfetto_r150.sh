set -euo pipefail

port=/home/yeisu/chromaos-port
src="$port/third_party_fetch/perfetto_r150_ca4508e8"
pin=ca4508e8f261cdaf3d5b48c9381a504b99b2669a
tree=03257904aa825196616671a6c580af956fa81dac
repo=https://chromium.googlesource.com/external/github.com/google/perfetto

if [[ ! -e "$src" ]]; then
  mkdir "$src"
  git -C "$src" init -q
fi
test -d "$src/.git"
current=$(git -C "$src" rev-parse --verify HEAD 2>/dev/null || true)
if [[ -z "$current" ]]; then
  GIT_TERMINAL_PROMPT=0 git -C "$src" -c http.lowSpeedLimit=1024 -c http.lowSpeedTime=25 fetch --depth=1 --no-tags "$repo" "$pin"
  git -C "$src" switch --detach "$pin"
fi
test "$(git -C "$src" rev-parse HEAD)" = "$pin"
test "$(git -C "$src" rev-parse 'HEAD^{tree}')" = "$tree"
git -C "$src" diff --quiet HEAD
git -C "$src" log -1 --format='%H %T %s'
