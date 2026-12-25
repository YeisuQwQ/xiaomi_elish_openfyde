# device-xiaomi-elish

面向 Xiaomi Pad 5 Pro Wi-Fi (`elish` / SM8250) 的 ChromaOS / FydeOS 设备配置包。

本目录只包含文本配置、rootfs 覆盖脚本与补丁模板，不包含 `boot/uefi.img`、`kernel/Image`、DTB、内核模块压缩包或固件压缩包。

## 使用方法

1. 使用 `kernel/` 下的构建脚本生成 `Image`、CSOT DTB 与内核模块，或从 `vendor/xiaomi-elish-linux` 构建对应版本的镜像；
2. 将生成的 `Image`、DTB、UEFI 文件放入 `boot/` 与 `kernel/` 对应路径；
3. 在内置 `linux` 分区（`/dev/sda36`，`partlabel: linux`）上构建镜像前，请完整备份 GPT 和该分区内容；
4. 校验配置（在包含 `vendor/chromaos` 工具源码的环境中运行）：

```bash
python3 tools/validate-device.py --device ../device/device-xiaomi-elish
```

`partlabel: linux` 与 `rootpart: 36` 专门用于本项目的内置 `linux` 分区，**不要**改成 `boot_a`、`super` 或 `userdata`。
