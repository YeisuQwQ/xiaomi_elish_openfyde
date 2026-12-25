set -euo pipefail

volume=/mnt/elish-r150-build
base="$volume/r150"
source="$base/chrome/src"
pin=ecc01deb9f16701663d9e1874aeca96216406b5b
tag=150.0.7871.208
url=https://chromium.googlesource.com/chromium/src.git
mirror=https://github.com/chromium/chromium.git
[[ "$(findmnt -n -o UUID --mountpoint "$volume")" == 8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2 ]]
mkdir -p "$base/chrome" "$base/logs"
[[ "$(realpath -e -- "$base/chrome")" == "$base/chrome" ]]
exec 9>"$base/chrome-fetch.lock"
flock -n 9
export GIT_TERMINAL_PROMPT=0
if [[ ! -e "$source" ]]; then
    mkdir "$source"
    git -C "$source" init -q
    git -C "$source" remote add origin "$url"
    git -C "$source" config remote.origin.promisor true
    git -C "$source" config remote.origin.partialclonefilter blob:none
    git -C "$source" sparse-checkout init --cone
    git -C "$source" sparse-checkout set build chrome/build
fi
[[ "$(realpath -e -- "$source")" == "$source" ]]
remote=$(git -C "$source" remote get-url origin)
[[ "$remote" == "$url" || "$remote" == "$mirror" ]]
if ! GIT_NO_LAZY_FETCH=1 git -C "$source" cat-file -e "$pin^{commit}" 2>/dev/null; then
    printf 'Fetching Chromium %s commit/tree into %s\n' "$tag" "$source"
    git -C "$source" -c protocol.version=2 -c http.lowSpeedLimit=1024 -c http.lowSpeedTime=35 \
        fetch --depth=1 --filter=blob:none --no-tags origin "refs/tags/$tag:refs/tags/$tag" \
        2>&1 | tee "$base/logs/chromium-fetch.log"
fi
[[ "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" == "$pin" ]]
if ! git -C "$source" rev-parse --verify HEAD >/dev/null 2>&1; then
    git -C "$source" remote set-url origin "$mirror"
    if ! git -C "$source" -c protocol.version=2 -c http.version=HTTP/1.1 -c http.lowSpeedLimit=1024 \
        -c http.lowSpeedTime=100 switch --detach "$pin" 2>&1 | tee "$base/logs/chromium-checkout.log"; then
        git -C "$source" remote set-url origin "$url"
        exit 1
    fi
fi
git -C "$source" remote set-url origin "$url"
[[ "$(git -C "$source" rev-parse HEAD)" == "$pin" ]]
[[ -f "$source/chrome/VERSION" && -f "$source/DEPS" ]]
python3 - "$source/chrome/VERSION" "$tag" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
fields = dict(line.strip().split('=', 1) for line in path.read_text().splitlines() if '=' in line)
version = '.'.join(fields[name] for name in ('MAJOR', 'MINOR', 'BUILD', 'PATCH'))
if version != sys.argv[2]:
    raise SystemExit(f'Unexpected Chromium source version {version}')
print(f'Chromium source version verified: {version}')
PY
git -C "$source" log -1 --format='%H %cs %s'
git -C "$source" sparse-checkout list
