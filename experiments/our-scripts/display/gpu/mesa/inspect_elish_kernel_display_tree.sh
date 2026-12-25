set -euo pipefail
w=/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-display.ew1oHglz
ls -la "$w" | head -n 20
du -sh "$w/linux-src" "$w/stage" 2>/dev/null || true
grep -E 'CONFIG_DRM_VMWGFX|CONFIG_DRM_TTM|CONFIG_LOCALVERSION|CONFIG_QUOTA=|CONFIG_QFMT_V2=|CONFIG_TCG_VTPM_PROXY=' "$w/linux-src/.config" 2>/dev/null || echo no-config
cat "$w/stage/kernelrelease" 2>/dev/null || true
