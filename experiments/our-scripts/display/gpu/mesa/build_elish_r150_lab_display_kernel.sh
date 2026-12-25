set -euo pipefail

lab=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab
reference="$lab/kernel-quota.Bpb65wMY"
source="$reference/linux-src"
pin=d984cb33081aba3bdbc88404b7899bad1b863d2b
uuid=8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2
volume=/mnt/elish-r150-build
build_base="$volume/r150"
storage=${ELISH_DISPLAY_STORAGE:-d}
check_headroom() {
    if [[ "$storage" == d ]]; then
        local actual
        actual=$(df -B1 --output=avail /mnt/d | awk 'NR == 2 { print $1 }')
        [[ "$actual" =~ ^[0-9]+$ && "$actual" -ge $(($1 * 1024**3)) ]] || {
            printf 'D is below the %s GiB host reserve\n' "$1" >&2
            exit 1
        }
    fi
}
case "$storage" in
    d)
        build_base="${lab%/*}/native-d-build"
        uuid=5f6064ee-d6fe-43ed-8441-fba4a8476204
        [[ "$(findmnt -n -o UUID -T "${build_base%/*}")" == "$uuid" ]]
        check_headroom 18
        mkdir -p "$build_base"
        [[ "$(realpath -e -- "$build_base")" == "$build_base" ]]
        ;;
    e) ;;
    *) exit 2 ;;
esac
[[ "$(findmnt -n -o UUID -T "$build_base")" == "$uuid" ]]
[[ "$(realpath -e "$source")" == "$source" && "$(git -C "$source" rev-parse HEAD)" == "$pin" ]]
[[ "$(<"$reference/stage/kernelrelease")" == 7.3.0-elish-arm64-labvtpm+ ]]
mode=${1:-configure}
[[ "$mode" == configure || "$mode" == build ]]
args=(ARCH=arm64 LLVM=1 CROSS_COMPILE=aarch64-linux-gnu- RUSTC=/usr/bin/false)
if [[ $# == 2 ]]; then
    work=$(realpath -e -- "$2")
    [[ "$(dirname "$work")" == "$build_base" && "$work" == "$build_base/kernel-display."* ]]
    [[ -f "$work/config.verified" && -f "$work/linux-src/.config" ]]
else
    [[ $# -le 1 ]]
    work=$(mktemp -d "$build_base/kernel-display.XXXXXXXX")
    printf 'Isolated display kernel: %s\n' "$work"
    mkdir "$work/linux-src"
    git -C "$source" archive "$pin" | tar -mxf - -C "$work/linux-src"
    printf '%s\n' "$pin" > "$work/source-revision"
    git -C "$source" diff --binary HEAD > "$work/reference-source.patch"
    git -C "$work/linux-src" apply --check "$work/reference-source.patch"
    git -C "$work/linux-src" apply "$work/reference-source.patch"
    cp -- "$source/.config" "$work/reference.config"
    cp "$work/reference.config" "$work/linux-src/.config"
    cd "$work/linux-src"
    scripts/config --set-str LOCALVERSION '-elish-arm64-labdisplay' \
        --enable VIRTIO_MENU --enable VIRTIO_PCI --enable VIRTIO_INPUT \
        --enable DRM_VIRTIO_GPU --enable DRM_VIRTIO_GPU_KMS
    make "${args[@]}" olddefconfig > "$work/configure.log" 2>&1
    scripts/diffconfig "$work/reference.config" .config | tee "$work/config.diff"
    python3 - "$work/reference.config" .config "$reference/stage/Image" <<'PY'
import gzip
import re
import sys
from pathlib import Path

def config(text):
    yes = dict(re.findall(r'^CONFIG_([A-Z\d_]+)=(.*)$', text, re.M))
    no = dict.fromkeys(re.findall(r'^# CONFIG_([A-Z\d_]+) is not set$', text, re.M), 'n')
    return no | yes

before, after = (config(Path(name).read_text()) for name in sys.argv[1:3])
raw = Path(sys.argv[3]).read_bytes()
start = raw.index(b'IKCFG_ST') + len(b'IKCFG_ST')
compiled = config(gzip.decompress(raw[start:raw.index(b'IKCFG_ED', start)]).decode())
assert compiled == before, 'Reference runtime kernel does not match its saved configuration'
required = {'VIRTIO_MENU', 'VIRTIO_PCI', 'VIRTIO_INPUT', 'DRM_VIRTIO_GPU', 'DRM_VIRTIO_GPU_KMS'}
assert all(after.get(key) == 'y' for key in required)
assert all(after.get(key) == before.get(key) for key in ('SECURITY', 'SECURITY_SELINUX', 'MODULE_SIG', 'QUOTA', 'QFMT_V2', 'TCG_VTPM_PROXY'))
changes = {key: after.get(key,'n') for key in before.keys() | after.keys() if before.get(key,'n') != after.get(key,'n')}
assert changes['LOCALVERSION'] == '"-elish-arm64-labdisplay"'
allowed = required | {'LOCALVERSION', 'VIRTIO_PCI_LIB', 'VIRTIO_PCI_LIB_LEGACY', 'VIRTIO_PCI_LEGACY', 'VIRTIO_DMA_SHARED_BUFFER'}
assert changes.keys() <= allowed and all(key == 'LOCALVERSION' or val == 'y' for key,val in changes.items()), changes
PY
    sha256sum .config > "$work/config.verified"
fi
[[ "$(<"$work/source-revision")" == "$pin" ]]
cd "$work/linux-src"
sha256sum -c "$work/config.verified"
printf 'Display kernel config verified: %s\n' "$work"
if [[ "$mode" == build ]]; then
    [[ ! -e "$work/stage/Image" ]]
    exec 8>"$work/build.lock"
    flock -n 8
    check_headroom 14
    make "${args[@]}" -j5 Image modules > "$work/build.log" 2>&1
    release=$(make -s "${args[@]}" kernelrelease)
    [[ "$release" == 7.3.0-elish-arm64-labdisplay || "$release" == 7.3.0-elish-arm64-labdisplay+ ]]
    check_headroom 12
    mkdir -p "$work/stage"
    make "${args[@]}" -j5 INSTALL_MOD_PATH="$work/stage" INSTALL_MOD_STRIP=1 modules_install > "$work/modules-install.log" 2>&1
    cp arch/arm64/boot/Image "$work/stage/Image"
    printf '%s\n' "$release" > "$work/stage/kernelrelease"
    test -s "$work/stage/lib/modules/$release/modules.dep"
    test -s "$work/stage/lib/modules/$release/kernel/drivers/char/tpm/tpm_vtpm_proxy.ko.zst"
    sha256sum "$work/stage/Image" > "$work/stage/Image.sha256"
    cmp -s "$source/.config" "$work/reference.config"
    printf 'Isolated display kernel bundle: %s/stage\n' "$work"
    if [[ "${ELISH_DISPLAY_RUN_PROBE:-}" == 1 ]]; then
        python3 -B "$(dirname "$(realpath "$0")")/run_elish_r150_display_probe.py" --stage "$work/stage"
    fi
fi
