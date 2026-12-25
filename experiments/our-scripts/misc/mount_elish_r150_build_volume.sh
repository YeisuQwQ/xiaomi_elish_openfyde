set -euo pipefail

store=/mnt/e/AI2/tmp/elish-r150-build-volume
mountpoint_dir=/mnt/elish-r150-build
label=ELISH_R150_LAB
uuid=8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2
image="$store/chromium-r150-ext4.raw"
capacity=$((320 * 1024**3))
mode=${1:-mount}
[[ "$mode" == mount || "$mode" == probe ]]
if [[ "$mode" == probe ]]; then
    mountpoint_dir=/mnt/elish-r150-build-probe
    label=ELISH_R150_PROBE
    uuid=68288b88-5ee6-4437-9781-f188030b06c4
    image="$store/transport-probe.raw"
    capacity=$((128 * 1024**2))
fi
[[ "$(realpath -e -- "$store")" == "$store" && -f "$image" && ! -L "$image" ]]
[[ "$(realpath -e -- "$image")" == "$image" && "$(stat -c '%h' -- "$image")" == 1 ]]
[[ "$(stat -c '%s' -- "$image")" == "$capacity" ]]
case "$(findmnt -n -o FSTYPE -T "$image")" in 9p|drvfs) ;; *) exit 1;; esac
[[ "$(id -u)" != 0 ]]
exec 9>"$store/$label.lock"
flock -n 9
sudo -n install -d -m 0755 -- "$mountpoint_dir"
[[ "$(realpath -e -- "$mountpoint_dir")" == "$mountpoint_dir" && -d "$mountpoint_dir" && ! -L "$mountpoint_dir" ]]

verify_mount() {
    local device type backing found_label found_uuid
    read -r device type < <(findmnt -n -o SOURCE,FSTYPE --mountpoint "$mountpoint_dir")
    [[ "$device" =~ ^/dev/loop[0-9]+$ && "$type" == ext4 ]]
    backing=$(sudo -n losetup --noheadings --output BACK-FILE "$device" | awk '{$1=$1;print}')
    [[ "$backing" == "$image" && "$(realpath -e -- "$backing")" == "$image" ]]
    read -r found_label found_uuid < <(findmnt -n -o LABEL,UUID --mountpoint "$mountpoint_dir")
    [[ "$found_label" == "$label" && "$found_uuid" == "$uuid" ]]
    df -h -- "$mountpoint_dir"
}

if mountpoint -q -- "$mountpoint_dir"; then
    verify_mount
    exit 0
fi
[[ -z "$(sudo -n losetup -j "$image")" ]]
if details=$(blkid -p -o export "$image"); then
    :
else
    rc=$?
    [[ "$rc" == 2 && -z "$details" ]]
    python3 - "$image" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
with path.open('rb') as stream:
    positions = (0, path.stat().st_size // 2, path.stat().st_size - 4096)
    for position in positions:
        stream.seek(position)
        if stream.read(4096) != bytes(4096):
            raise SystemExit('Refusing to format a nonempty lab container')
PY
    mkfs.ext4 -q -F -m 0 -b 4096 -L "$label" -U "$uuid" \
        -E "nodiscard,lazy_itable_init=1,lazy_journal_init=1,root_owner=$(id -u):$(id -g)" -- "$image"
fi
details=$(blkid -p -o export "$image")
printf '%s\n' "$details" | awk -F= -v want="$uuid" -v label="$label" '
    $1=="TYPE" && $2=="ext4" {type=1} $1=="UUID" && $2==want {uuid=1} $1=="LABEL" && $2==label {name=1}
    END {exit !(type && uuid && name)}'
sudo -n mount -t ext4 -o loop,nosuid,nodev,noatime -- "$image" "$mountpoint_dir"
verify_mount
[[ -w "$mountpoint_dir" && "$(stat -c '%u' -- "$mountpoint_dir")" == "$(id -u)" ]]
if [[ "$mode" == probe ]]; then
    scratch=$(mktemp -d "$mountpoint_dir/io-check.XXXXXXXX")
    printf 'ext4-over-drvfs\n' > "$scratch/TestUpper"
    printf 'case-sensitive\n' > "$scratch/testupper"
    ln -s TestUpper "$scratch/link"
    [[ "$(stat -c '%i' -- "$scratch/TestUpper")" != "$(stat -c '%i' -- "$scratch/testupper")" ]]
    [[ "$(readlink "$scratch/link")" == TestUpper ]]
    cmp "$scratch/TestUpper" "$scratch/link"
    sync -f "$scratch"
    verify_mount
    sudo -n umount -- "$mountpoint_dir"
    [[ ! -n "$(sudo -n losetup -j "$image")" ]]
    printf 'Probe passed: case sensitivity, POSIX links, and writes on E-drive ext4\n'
fi
