set -euo pipefail
w=/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-display.ew1oHglz
src="$w/linux-src"
tar -C "$w" -czf /mnt/e/AI2/tmp/kernel-display.ew1oHglz-stage.tar.gz stage
cp "$src/.config" "$src/.config.display.bak"
cd "$src"
scripts/config --module DRM_VMWGFX --set-str LOCALVERSION '-elish-arm64-labvmw'
make ARCH=arm64 LLVM=1 CROSS_COMPILE=aarch64-linux-gnu- RUSTC=/usr/bin/false olddefconfig > "$w/configure-vmwgfx.log" 2>&1
scripts/diffconfig "$src/.config.display.bak" "$src/.config" > "$w/config-vmwgfx.diff"
grep -E 'VMWGFX|LOCALVERSION|DRM_TTM|DRM_VIRTIO|QUOTA|QFMT_V2|TCG_VTPM' "$src/.config" > "$w/config-vmwgfx-check.txt"
make ARCH=arm64 LLVM=1 CROSS_COMPILE=aarch64-linux-gnu- RUSTC=/usr/bin/false -j8 Image modules > "$w/build-vmwgfx.log" 2>&1
release=$(make -s ARCH=arm64 LLVM=1 CROSS_COMPILE=aarch64-linux-gnu- RUSTC=/usr/bin/false kernelrelease)
printf '%s\n' "$release" > "$w/release-vmwgfx.txt"
rm -rf "$w/stage-vmwgfx"
make ARCH=arm64 LLVM=1 CROSS_COMPILE=aarch64-linux-gnu- RUSTC=/usr/bin/false INSTALL_MOD_PATH="$w/stage-vmwgfx" INSTALL_MOD_STRIP=1 modules_install > "$w/modules-install-vmwgfx.log" 2>&1
mkdir -p "$w/stage-vmwgfx"
cp arch/arm64/boot/Image "$w/stage-vmwgfx/Image"
printf '%s\n' "$release" > "$w/stage-vmwgfx/kernelrelease"
sha256sum "$w/stage-vmwgfx/Image" > "$w/stage-vmwgfx/Image.sha256"
find "$w/stage-vmwgfx/lib/modules" -name 'vmwgfx.ko*' -o -name 'drm_ttm_helper.ko*' -o -name 'ttm.ko*' | tee "$w/vmwgfx-modules.txt"
echo done
