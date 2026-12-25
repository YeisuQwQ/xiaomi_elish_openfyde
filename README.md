# Xiaomi Pad 5 Pro Wi-Fi（elish）OpenFyde 移植

本仓库面向 **Xiaomi Pad 5 Pro Wi-Fi**（代号 `elish`、骁龙 870 / SM8250、CSOT / BOE 屏幕），公开 OpenFyde / FydeOS 移植所需的**源码、内核补丁、设备树、配置文件和构建脚本**。

你可以：
- **自己从源码构建**：仓库提供的 `0001` 内核补丁和 `defconfig-elish-7.3.8.config` 已在全新解压的 Linux 7.3.8 源码树上通过**从零全量编译测试**（实测编出 `Image`、CSOT 和 BOE 两个 DTB）；
- **直接下载测试内核**：到 [Releases](https://github.com/YeisuQwQ/xiaomi_elish_openfyde/releases) 下载已编译好的内核 Image、DTB 和打包好的 `boot.img`（仅供 `fastboot boot` 临时测试，详见 Release 说明）；
- **构建 FydeOS 设备包**：仓库内置 `device/device-xiaomi-elish` 设备清单（面向内置 `linux` 分区 `/dev/sda36`）与 ChromaOS 构建器源码。

## 目前实测到哪一步

在真实 elish 平板上已经验证：
- 内核从内置 `/dev/sda36`（GPT 标签 `linux`）挂载根文件系统；
- 原版 Upstart 作为 PID 1 启动并执行启动任务；
- DRM 点亮 1600×2560 屏幕，Chromium 欢迎页（OOBE）显示；
- `ElisTouchScreen` 触摸设备被 Chromium 打开；
- QCA6390 无线网卡可以创建 `wlan0`、扫描热点并在 FydeOS 网络选择页面显示热点列表；
- USB RNDIS 维护网络与 SSH 可用于远程调试。

尚未完全解决的部分：
- **Wi-Fi“正在连接”**：Wi-Fi 已能关联路由器（WPA 状态 `completed`），但 DHCP 地址分配与 PatchPanel 服务在未完整启动的原生环境会报错，导致拿不到 IPv4 地址；
- **访客桌面完整进入**：加密保险库挂载和加密后端仍需联调；
- **持久自动启动**：目前图形与无线启动辅助脚本尚未全部固化为默认自启流程；
- 电池、充电、音频、蓝牙、休眠、摄像头和 USB-C 外设仍需验证。

## 能不能直接刷入？

**当前阶段不建议普通用户直接刷写 `flash` 到任何分区。** 原因是：
1. 系统进入完整桌面和联网还需要人工处理 DHCP / PatchPanel / 加密挂载环境，尚不是“刷入即进桌面”的成品系统；
2. 第一次测试请务必使用 `fastboot boot <boot.img>` **临时启动**，不改动磁盘上的任何分区；
3. 任何时候都不要覆盖 `boot_a`、`super`、`userdata`、`esp` 或 `dtbo`。本项目测试的内置根分区是标签为 `linux` 的 `/dev/sda36`，操作前必须备份 GPT 与该分区。

## 目录说明

```text
device/
  device-xiaomi-elish/   ChromaOS / FydeOS 设备清单 device.yaml
kernel/
  build/                 经编译测试的内核 Image/DTB 与模块构建脚本
  configs/               经编译验证的完整 defconfig-elish-7.3.8.config 与片段
  dts/                   CSOT / BOE 设备树源码及验证过的 hybrid DTB 反编译文本
  patches/               干净的 Linux 7.3.8 补丁与 series 文件
  probes/                早期内核启动测试源码
  elish_dtb.S            可选的内嵌 DTB 汇编模板
runtime/
  touch/                 触控桥源码
  usb/                   USB RNDIS 维护网络源码
  wifi/                  QCA6390 与原生网络服务启动脚本
tools/
  inspect/               设备检查脚本
  pack/                  boot.img 打包脚本（只生成文件，不刷写）
  probe/                 内置盘只读探测源码
vendor/
  chromaos/              Project ChromaOS 构建器源码（MIT）
  xiaomi-elish-linux/    elish 内核与固件集成脚本（含本地配置修正）
experiments/             移植过程中的自写调试脚本与补丁归档（仅作回溯参考）
docs/                    构建指南、测试步骤和实验笔记
```

## 从零构建（最简步骤）

请先阅读详细文档：[docs/build-and-boot.md](docs/build-and-boot.md)。

关键前提：
- 解压 Linux 7.3.8 源码包必须用 Linux 下系统自带的 **`tar -xf`**（保留软链接）。**不要用 Python `tarfile` 在 Windows 上解压**，否则软链接损坏会导致编译报 `unistd_64.h` 缺失；
- 安装 `clang`、`lld`、`aarch64-linux-gnu-gcc`、`bc`、`bison`、`flex`、`libssl-dev`、`dtc` 等工具链。

执行：

```bash
python3 kernel/build/build-image-and-dtb.py \
  --source /path/to/linux-elish-7.3.8 \
  --apply-patches \
  --out ./out/kernel

python3 tools/pack/pack-boot-image.py \
  --kernel ./out/kernel/Image \
  --out ./out/fydeos-elish-boot.img
```

然后仅临时启动：

```bash
fastboot -s <你的设备序列号> boot ./out/fydeos-elish-boot.img
```

> 如果平板连续测试失败后报 `Load Error`，先执行 `fastboot -s <序列号> reboot bootloader` 重置引导器状态再试。

## 第三方代码与许可证

- 本仓库原创脚本和文档默认采用 MIT License（见 [LICENSE](LICENSE)）。
- `vendor/chromaos/` 来自 [Project-ChromaOS/ChromaOS](https://github.com/Project-ChromaOS/ChromaOS)，遵循其 MIT 许可证。
- `vendor/xiaomi-elish-linux/` 整理自 [lgs3137/xiaomi-elish-linux](https://github.com/lgs3137/xiaomi-elish-linux)，仅包含源码、脚本和配置，不含原厂固件与预编译镜像；请遵循原项目的授权说明。
- `kernel/dts/` 和 `kernel/patches/` 基于 Linux 内核，遵循 GPL-2.0。

欢迎通过 Issue / Pull Request 提交改进，请不要附带私钥、个人日志或编译产物。
