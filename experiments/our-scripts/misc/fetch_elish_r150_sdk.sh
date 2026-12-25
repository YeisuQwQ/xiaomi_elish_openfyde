set -euo pipefail

volume=/mnt/elish-r150-build
base="$volume/r150"
sdk="$base/sdk"
archive=https://storage.googleapis.com/chromiumos-image-archive/arm64-generic-public/R150-16700.56.0
toolchain=https://storage.googleapis.com/chromiumos-sdk/2026/05/aarch64-cros-linux-gnu-2026.05.31.85132.tar.xz
manifest=https://storage.googleapis.com/chromiumos-manifest-versions/buildspecs/150/16700.56.0.xml
tools=$(dirname "$(realpath "$0")")
[[ "$(findmnt -n -o UUID --mountpoint "$volume")" == 8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2 ]]
mkdir -p "$sdk/archives" "$sdk/extracted" "$base/logs"
[[ "$(realpath -e -- "$sdk")" == "$sdk" ]]
exec 9>"$sdk/acquire.lock"
flock -n 9
cd "$sdk"
cc -O3 -std=c11 -Wall -Wextra -Werror "$tools/elish_r150_crc32c.c" -o elish-crc32c
printf '123456789' > crc32c-vector
[[ "$(./elish-crc32c crc32c-vector)" == e3069283 ]]

fetch() {
    local name=$1 url=$2 size=$3 expected=$4 part="$sdk/archives/$1.partial" dst="$sdk/archives/$1"
    if [[ ! -f "$dst" ]]; then
        [[ ! -L "$part" && ! -L "$dst" ]]
        if [[ ! -f "$part" || "$(stat -c '%s' -- "$part")" -lt "$size" ]]; then
            curl --fail --location --retry 2 --retry-delay 2 --connect-timeout 15 --speed-limit 1024 --speed-time 80 \
                --max-time 1400 --no-progress-meter --continue-at - --output "$part" "$url"
        fi
        [[ "$(stat -c '%s' -- "$part")" == "$size" && "$(./elish-crc32c "$part")" == "$expected" ]]
        printf 'Verified %s: %s bytes, CRC32C %s\n' "$name" "$size" "$expected"
        ln -- "$part" "$dst"
    else
        [[ ! -L "$dst" && "$(stat -c '%s' -- "$dst")" == "$size" && "$(./elish-crc32c "$dst")" == "$expected" ]]
        printf 'Reused verified %s\n' "$name"
    fi
}

fetch sdk-environment.tar.xz "$archive/environment_chromeos-base_chromeos-chrome.tar.xz" 49536 a635b722 &
env_pid=$!
fetch sdk-sysroot.tar.xz "$archive/sysroot_chromeos-base_chromeos-chrome.tar.xz" 909816728 27153410 &
sys_pid=$!
fetch sdk-arm64-toolchain.tar.xz "$toolchain" 739010592 8c69b55b &
tc_pid=$!
rc=0
for pid in "$env_pid" "$sys_pid" "$tc_pid"; do wait "$pid" || rc=1; done
((rc == 0))

curl -fsSL --max-time 25 "$manifest" -o "$sdk/release-manifest.xml"
curl -fsSL --max-time 25 "$archive/build_report.json" -o "$sdk/public-build-report.json"
python3 - <<'PY'
import json
import xml.etree.ElementTree as ET
from pathlib import Path

report = json.loads(Path('public-build-report.json').read_text())
source = ET.parse('release-manifest.xml').getroot()
projects = {p.get('path', p.get('name')): p.get('revision') for p in source.findall('project')}
assert report['sdkVersion'] == '2026.05.31.85132'
assert 'aarch64-cros-linux-gnu' in report['toolchains']
assert projects['chromite'] == '1d021841eae4509acf6392b66527dcabe08f9e58'
assert projects['src/third_party/chromiumos-overlay'] == '9177b46f65284774e9a6b32247764d14a8836343'
print('R150 public SDK metadata and source map match', flush=True)
PY

unpack() {
    local variant=$1 compressed=$2 dir
    if [[ -e "$sdk/extracted/$variant" ]]; then
        [[ -d "$sdk/extracted/$variant" && ! -L "$sdk/extracted/$variant" ]]
        printf 'Reused extracted SDK %s\n' "$variant"
        return
    fi
    dir=$(mktemp -d "$sdk/extracted/$variant.unpack.XXXXXXXX")
    tar --extract --xz --no-same-owner --no-same-permissions --file "$sdk/archives/$compressed" --directory "$dir"
    mv -nT -- "$dir" "$sdk/extracted/$variant"
    [[ ! -e "$dir" ]]
    printf 'Extracted: %s/extracted/%s\n' "$sdk" "$variant"
}
unpack environment sdk-environment.tar.xz
unpack sysroot sdk-sysroot.tar.xz
unpack toolchain sdk-arm64-toolchain.tar.xz
sha256sum "$sdk/archives/"*.tar.xz > "$sdk/SDK-SHA256SUMS"
printf 'Verified matching ARM64 build inputs in %s\n' "$sdk"
