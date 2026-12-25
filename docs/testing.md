# 测试流程

## 启动前

确认 bootloader 已解锁、设备电量充足、数据线稳定，并且已经准备原厂恢复方案。第一次测试只执行 `fastboot boot`，不执行 `fastboot flash`。

## 内置分区检查

进入临时维护环境后，先确认根分区身份：

```bash
readlink /proc/1/exe
awk '$5=="/" {print}' /proc/1/mountinfo
cat /sys/class/block/sda36/uevent
```

期望看到 PID 1 为 Upstart，根文件系统来自 `/dev/sda36`，分区标签为 `linux`，并且根挂载为只读。

## 显示和触摸

```bash
cat /sys/class/drm/card0-DSI-1/enabled
cat /sys/class/drm/card0-DSI-1/modes
cat /sys/class/input/event*/device/name
```

应当能看到已启用的 DSI 输出、1600×2560 模式和 `ElisTouchScreen`。

## Wi-Fi

运行 `runtime/wifi/wifi-up.sh` 前，确认 USB RNDIS 地址仍然是 `10.77.0.1/24`。脚本会加载 PCIe 供电时序和 `ath11k_pci`，启动 `wpa_supplicant`，再在独立 mount namespace 中启动 shill，避免 USB 维护接口被 shill 接管。

验证：

```bash
iw dev wlan0 link
ip addr show wlan0
ip route
dbus-send --system --print-reply --dest=org.chromium.flimflam \
  / org.chromium.flimflam.Manager.GetProperties
```

关联成功但没有 IPv4 地址时，继续检查 DHCP 目录、dhcpcd 和 PatchPanel；不要把这种现象误判为 Wi-Fi 密码错误。

## 日志

发生异常时优先从 Recovery 只读复制 `/sys/fs/pstore`。不要为了读取日志而刷写或清除分区。日志中如果包含设备地址、SSID、密码、个人路径或 SSH 公钥，提交前必须脱敏。
