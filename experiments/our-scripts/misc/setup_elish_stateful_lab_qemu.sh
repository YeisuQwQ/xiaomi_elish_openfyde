set -euo pipefail

work=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab
mkdir -p "$work/qemu-debs" "$work/qemu-local"
cd "$work/qemu-debs"
apt-get -s --no-install-recommends install qemu-system-arm > install-plan.txt
mapfile -t packages < <(awk '/^Inst / { pkg=$2; sub(/^Inst [^ ]+ \(/, ""); sub(/ .*/, ""); print pkg "=" $0 }' install-plan.txt)
if ((${#packages[@]})); then
    apt-get -o Acquire::Retries=1 -o Acquire::http::Timeout=20 download "${packages[@]}"
fi
for pkg in ./*.deb; do
    [[ -f "$pkg" ]] || continue
    dpkg-deb --extract "$pkg" "$work/qemu-local"
done
qemu="$work/qemu-local/usr/bin/qemu-system-aarch64"
if [[ ! -x "$qemu" ]]; then
    qemu=$(command -v qemu-system-aarch64)
fi
export LD_LIBRARY_PATH="$work/qemu-local/usr/lib/x86_64-linux-gnu:$work/qemu-local/lib/x86_64-linux-gnu"
"$qemu" --version
"$qemu" -machine virt -device help | awk '/ich9-ahci|ide-hd|virtio-blk-device|pl011/ {print}'
printf 'QEMU ready in %s\n' "$work"
