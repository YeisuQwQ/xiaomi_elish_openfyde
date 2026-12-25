set -euo pipefail

base=/mnt/elish-r150-build/r150
tools=$(dirname "$(realpath "$0")")
[[ $# == 1 ]]
work=$(realpath -e -- "$1")
[[ "$(dirname -- "$work")" == "$base" && "$work" == "$base/libchrome-sdk."* ]]
[[ "$(findmnt -n -o UUID --mountpoint /mnt/elish-r150-build)" == 8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2 ]]
cd "$work"
test -s out/aarch64/build.ninja
test -s "$work/protobuf-23.3/src/google/protobuf/port_def.inc"
exec 8>build.lock
flock -n 8
export PATH="$work/host-bin:$PATH" PYTHONDONTWRITEBYTECODE=1
ninja -C out/aarch64 -j7 base-core base-crypto base-dbus base-policy mojo 2>&1 | tee mojo-build.log
for file in libbase-core.so libbase-crypto.so libbase-dbus.so libbase-policy.so libmojo.so; do test -s "out/aarch64/lib/$file"; done
printf 'Mojo and base libraries linked in %s/out/aarch64/lib\n' "$work"
bash "$tools/probe_elish_r150_mojo_suite.sh" "$work"
