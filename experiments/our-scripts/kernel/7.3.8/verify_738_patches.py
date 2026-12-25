from pathlib import Path

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
t1 = (SRC/'arch/arm64/mm/init.c').read_text()
print('free_initmem poison patched:', '-1, "unused kernel"' in t1)
t2 = (SRC/'drivers/gpu/drm/drm_connector.c').read_text()
print('orientation NORMAL forced:', 'info->panel_orientation = DRM_MODE_PANEL_ORIENTATION_NORMAL;' in t2)
t3 = (SRC/'arch/arm64/kernel/traps.c').read_text()
print('RCpc emulator patched:', 'try_emulate_rcpc_load' in t3)
print('drm_gem bypass patched:', '0 && !drm_vma_node_is_allowed' in (SRC/'drivers/gpu/drm/drm_gem.c').read_text())

# Check if DRM file permissions (drm_file.c) need opening renderD/card0 to non-master for Chrome session_manager running as non-root user chronos
df = SRC/'drivers/gpu/drm/drm_file.c'
dft = df.read_text()
import re
for m in re.finditer(r'FMODE_|capable\(CAP_SYS_ADMIN\)|ns_capable', dft):
    pass
# Chrome runs as user chronos (minijail -u session_manager then chrome drops to chronos). In previous working kernel, chrome opened /dev/dri/card0 via `drm_file` patch. Find what check blocked chronos opening card0:
# In Linux DRM `drm_open` / `drm_is_primary_client` / `drm_master_open`, normally any user in group video can open card0 (mode 0660 root:video). Check udev rule on rootfs sets video group to card0:
print('drm_file open func lines with checks:')
i = dft.find('static int drm_open(')
if i < 0: i = dft.find('int drm_open(')
print(dft[i:i+1500])
