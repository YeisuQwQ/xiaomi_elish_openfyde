set -euo pipefail

project=/home/yeisu/chromaos-port/xiaomi-elish-linux
lab=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab
base="$project/build/linux-src"
baseline="$project/build/kernel-out/esp/Image"
pin=d984cb33081aba3bdbc88404b7899bad1b863d2b
args=(ARCH=arm64 LLVM=1 CROSS_COMPILE=aarch64-linux-gnu- RUSTC=/usr/bin/false)
variant=labquota
if [[ ${1:-} == --with-vtpm ]]; then
    variant=labvtpm
    shift
fi
(( $# <= 1 ))
test "$(git -C "$base" rev-parse HEAD)" = "$pin"
cmp -s "$base/arch/arm64/boot/Image" "$baseline"
if (($# == 0)); then
    work=$(mktemp -d "$lab/kernel-quota.XXXXXXXX")
    mkdir "$work/linux-src" "$work/stage"
    rsync -a --exclude=/certs/signing_key.pem "$base/" "$work/linux-src/"
else
    work=$(realpath -e -- "$1")
    [[ "$(dirname -- "$work")" == "$lab" && "$work" == "$lab/kernel-quota."* ]]
    [[ ! -e "$work/stage/Image" && ! -L "$work/stage/Image" ]]
fi
target="$work/linux-src"
[[ -d "$target/.git" && ! -L "$target" && -d "$work/stage" && ! -L "$work/stage" ]]
[[ ! "$target/.config" -ef "$base/.config" ]]
printf 'Kernel lab work directory: %s\n' "$work"
git -C "$base" diff --binary HEAD > "$work/baseline-source.patch"
git -C "$target" diff --binary HEAD > "$work/copied-source.patch"
cmp -s "$work/baseline-source.patch" "$work/copied-source.patch"
cd "$target"
cp "$base/.config" .config
cp .config "$work/baseline.config"
scripts/config --enable QFMT_V2 --set-str LOCALVERSION "-elish-arm64-$variant"
if [[ "$variant" == labvtpm ]]; then
    scripts/config --module TCG_VTPM_PROXY
fi
make "${args[@]}" olddefconfig > "$work/configure.log" 2>&1
scripts/diffconfig "$work/baseline.config" .config | tee "$work/config.diff"
python3 - "$work/baseline.config" "$target/.config" "$variant" <<'PY'
import re
import sys
from pathlib import Path


def entries(name):
    cfg = Path(name).read_text()
    on = dict(re.findall(r'^CONFIG_([\w]+)=(.*)$', cfg, re.M))
    off = dict.fromkeys(re.findall(r'^# CONFIG_([\w]+) is not set$', cfg, re.M), 'n')
    return off | on


before, after = map(entries, sys.argv[1:3])
variant = sys.argv[3]
changes = {k: (before.get(k, 'n'), after.get(k, 'n')) for k in before.keys() | after.keys()
           if before.get(k, 'n') != after.get(k, 'n')}
expected = {'LOCALVERSION': ('"-elish-arm64"', f'"-elish-arm64-{variant}"'),
            'QFMT_V2': ('n', 'y'), 'QUOTA_TREE': ('n', 'y')}
if variant == 'labvtpm':
    expected['TCG_VTPM_PROXY'] = ('n', 'm')
if changes != expected or after.get('QUOTA') != 'y':
    raise SystemExit(f'Unexpected kernel option changes: {changes}')
PY
printf 'Building isolated kernel and matching modules: %s\n' "$variant"
if ! make "${args[@]}" -j9 Image modules > "$work/build.log" 2>&1; then
    printf 'Kernel build failed; see %s/build.log\n' "$work" >&2
    exit 1
fi
release=$(make -s "${args[@]}" kernelrelease)
if [[ "$release" != "7.3.0-elish-arm64-$variant" && "$release" != "7.3.0-elish-arm64-$variant+" ]]; then
    printf 'Unexpected lab kernel release: %s\n' "$release" >&2
    exit 1
fi
if ! make "${args[@]}" -j8 INSTALL_MOD_PATH="$work/stage" INSTALL_MOD_STRIP=1 modules_install > "$work/modules-install.log" 2>&1; then
    printf 'Module staging failed; see %s/modules-install.log\n' "$work" >&2
    exit 1
fi
cp arch/arm64/boot/Image "$work/stage/Image"
printf '%s\n' "$release" > "$work/stage/kernelrelease"
test -s "$work/stage/lib/modules/$release/modules.dep"
if [[ "$variant" == labvtpm ]]; then
    test -s "$work/stage/lib/modules/$release/kernel/drivers/char/tpm/tpm_vtpm_proxy.ko.zst"
fi
python3 - "$work/stage/Image" "$variant" <<'PY'
import gzip
import sys
from pathlib import Path

path = Path(sys.argv[1])
data = path.read_bytes()
assert data[56:60] == b'ARM\x64', path
start = data.index(b'IKCFG_ST') + 8
end = data.index(b'IKCFG_ED', start)
config = set(gzip.decompress(data[start:end]).decode().splitlines())
assert {'CONFIG_QUOTA=y', 'CONFIG_QFMT_V2=y', 'CONFIG_QUOTA_TREE=y'} <= config
if sys.argv[2] == 'labvtpm':
    assert 'CONFIG_TCG_VTPM_PROXY=m' in config
PY
cmp -s "$base/.config" "$work/baseline.config"
cmp -s "$base/arch/arm64/boot/Image" "$baseline"
sha256sum "$work/stage/Image"
printf 'Validated kernel lab bundle: %s/stage\n' "$work"
