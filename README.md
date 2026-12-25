# Xiaomi Pad 5 Pro Wi-Fi（elish）OpenFyde 移植

本仓库面向 **Xiaomi Pad 5 Pro Wi-Fi**（代号 `elish`、骁龙 870 / SM8250、CSOT 屏幕），整理并公开 OpenFyde / FydeOS 移植所需的**未构建源码、内核补丁、设备树、配置文件和辅助脚本**。

> 本仓库只包含文本源码与配置，**不包含**编译好的系统镜像、内核二进制、UEFI 镜像或厂商固件压缩包。

## 你能用这个项目做什么

1. **自己构建内核与模块**：仓库提供 Linux 7.3.8 针对 elish 的源码补丁、设备树源文件、内核配置片段和构建脚本；
2. **生成 FydeOS 设备包**：仓库内置 `device/device-xiaomi-elish` 设备清单，以及通用 ChromaOS 构建器源码，可自行构建针对内置 `linux` 分区（`/dev/sda36`）的 FydeOS 镜像；
3. **临时启动和排查问题**：提供 USB RNDIS 维护网络、Wi-Fi 启动、触摸桥和物理分区只读探测等源码，用于定位启动、显示和联网问题。

## 目前实测到哪一步

截至当前真机验证，以下环节已经在 `elish` 实机上跑通：

- 内核从内置 `/dev/sda36`（GPT 标签 `linux`）挂载根文件系统；
- 原版 Upstart 作为 PID 1 启动，并触发启动任务；
- DRM 驱动 1600×2560 屏幕点亮，Chromium / OOBE 欢迎界面显示；
- `ElisTouchScreen` 触摸设备被 Chromium 打开；
- QCA6390 无线网卡加载，底层扫描正常，FydeOS 网络选择页面显示多个 Wi-Fi 条目；
- USB RNDIS 维护网络与 SSH 可用于远程调试。

尚未完全解决的部分：

- **DHCP 与 PatchPanel 联网流程**：Wi-Fi 关联成功后，需要补齐临时环境的 DHCP 目录与 PatchPanel 服务，否则界面会一直显示“正在连接”；
- **访客桌面完整进入**：加密挂载命名空间、加密后端和磁盘空间保护仍需联调；
- **长期稳定启动**：目前的图形与无线辅助步骤主要保存在内存挂载中，尚未封装成完全自动化的持久系统镜像；
- 电池、充电、音频、蓝牙、休眠、摄像头和 USB-C 外设需要逐项验证。

## 目录说明

```text
device/
  device-xiaomi-elish/   ChromaOS / FydeOS 设备清单 device.yaml 与覆盖配置
  elish/                 设备说明
kernel/
  build/                 内核 Image、DTB 与 UFS 模块构建脚本
  configs/               elish OpenFyde 内核配置片段
  dts/                   elish BOE / CSOT 设备树源码
  patches/               针对 Linux 7.3.8 源码的内核补丁与 series
  probes/                内核早期启动测试源码
runtime/
  touch/                 触控桥源码
  usb/                   USB RNDIS 维护网络源码
  wifi/                  QCA6390 与原生网络服务启动脚本
tools/
  inspect/               设备与仓库安全检查脚本
  pack/                  镜像打包辅助脚本（不刷写）
  probe/                 内置盘只读探测源码
vendor/
  chromaos/              Project ChromaOS 构建器源码（MIT）
  xiaomi-elish-linux/    elish 内核与固件集成脚本（已包含本地配置修正）
```

## 准备环境

构建主机建议使用 Linux 或 WSL（Debian / Ubuntu）：

- `clang`、`lld`、`llvm` 或 `aarch64-linux-gnu-gcc` 交叉工具链；
- `make`、`bc`、`bison`、`flex`、`libssl-dev`、`device-tree-compiler`；
- `git`、`python3`、`mtools`、`dosfstools`、`e2fsprogs`、`sgdisk`、`zstd`；
- 真机测试需要 Android Platform Tools（`fastboot`、`adb`）和解锁 bootloader 的平板。

电量请务必充到 **30% 以上**，最好接上充电器。

## 安全须知（必读）

1. **先临时启动，再考虑刷写**：第一次测试一律使用 `fastboot boot <镜像>`，不要直接 `fastboot flash`；
2. **保护手机系统分区**：不要覆盖 `boot_a`、`super`、`userdata` 或 `esp`。本项目的物理根文件系统目标是标签为 `linux` 的 `/dev/sda36`；
3. **先备份**：操作内置分区前请备份 GPT 和重要数据；
4. **不要用 U 盘或外接键鼠作为依赖**：调试优先走 USB 数据线上的 Fastboot、ADB 或 RNDIS。

## 构建步骤（概览）

### 1. 准备内核源码并应用补丁

下载对应版本的 Linux 7.3.8 源码，在源码根目录执行：

```bash
git apply --check /path/to/kernel/patches/0001-elish-7.3.8-display-rcpc-pac-initmem-drm.patch
git apply /path/to/kernel/patches/0001-elish-7.3.8-display-rcpc-pac-initmem-drm.patch
cp /path/to/kernel/dts/sm8250-xiaomi-elish-* arch/arm64/boot/dts/qcom/
```

也可参考 `vendor/xiaomi-elish-linux/scripts/build-kernel.sh` 自动获取 SM8250 分支源码并应用完整补丁集。

### 2. 配置与编译

```bash
export ARCH=arm64
export LLVM=1
export CROSS_COMPILE=aarch64-linux-gnu-
export ELISH_KERNEL_SOURCE=/path/to/linux-elish-7.3.8

# 合入配置片段后 olddefconfig
python3 kernel/build/build-image-and-dtb.py
export ELISH_MODULE_OUTPUT=./out/modules
python3 kernel/build/build-ufs-modules.py
```

### 3. 构建 FydeOS 设备镜像（仅生成文件）

把编译得到的 `Image`、DTB、模块压缩包以及你自行合法获取的 FydeOS VMware ARM64 镜像放入对应目录后，参考：

- `device/device-xiaomi-elish/README.md`
- `vendor/chromaos/README.md`

先用 `tools/validate-device.py` 检查 `device.yaml` 格式，再在离线目录中生成测试镜像。

## 测试与排错

详见 [docs/testing.md](docs/testing.md)。

遇到 Wi-Fi 一直“正在连接”时，先看是不是拿到了 IPv4 地址：

```bash
iw dev wlan0 link
ip addr show wlan0
```

如果已经显示 `connected` 或 WPA 状态为 `completed`，但没有 IPv4 地址，说明卡在 DHCP / PatchPanel，而不是密码错误。请把脱敏后的日志整理后通过 Issue 反馈。

## 第三方代码与许可证

- 本仓库原创脚本和文档默认采用 MIT License（见 [LICENSE](LICENSE)）。
- `vendor/chromaos/` 来自 [Project-ChromaOS/ChromaOS](https://github.com/Project-ChromaOS/ChromaOS)，遵循其 MIT 许可证。
- `vendor/xiaomi-elish-linux/` 整理自 [lgs3137/xiaomi-elish-linux](https://github.com/lgs3137/xiaomi-elish-linux)，仅保留源码、脚本和配置；原厂固件和预编译镜像未包含在内，其授权与下载请遵循原项目说明。
- `kernel/dts/` 与补丁基于上游 Linux 内核，遵循 GPL-2.0。

欢迎通过 Pull Request 提交源码改进，但请不要在 PR 中附带私钥、日志或编译产物。
