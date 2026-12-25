set -euo pipefail

lab=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab
source="$lab/rootdev-9c3929cc"
repo=https://chromium.googlesource.com/chromiumos/third_party/rootdev
revision=9c3929cc9f7b9d3fd11783bff6f90ebd52847aaa
tree=60b082d94ded6e7f6c9b76b75150b9f3431bb27a
if [[ ! -e "$source" ]]; then
    mkdir "$source"
    git -C "$source" init -q
fi
if ! git -C "$source" rev-parse --verify HEAD >/dev/null 2>&1; then
    GIT_TERMINAL_PROMPT=0 git -C "$source" -c http.lowSpeedLimit=1024 -c http.lowSpeedTime=20 fetch --depth=1 --no-tags "$repo" "$revision"
    git -C "$source" switch --detach "$revision"
fi
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse 'HEAD^{tree}')" = "$tree"
git -C "$source" diff --quiet HEAD
git -C "$source" log -1 --format='%H %T %s'
