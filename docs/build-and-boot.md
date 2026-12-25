# 从零构建可启动内核（已实机与干净环境验证）

本页描述的是**在全新 Linux / WSL 环境从零构建出可启动内核 Image 与 DTB**的完整流程。仓库中的 `kernel/patches/0001-elish-7.3.8-rcpc-pac-initmem-drm-orientation.patch` 和 `kernel/configs/defconfig-elish-7.3.8.config` 已在全新的 Linux 7.3.8 解压源码树上完成**从零全量编译验证**。

## 1. 准备系统依赖

Debian / Ubuntu / WSL2：

```bash
sudo apt update
sudo apt install -y build-essential bc bison flex libssl-dev libelf-dev \
  device-tree-compiler python3 git cpio kmod zstd \
  clang lld llvm gcc-aarch64-linux-gnu android-sdk-libsparse-utils
```

> 注意：如果解压内核压缩包，**请使用 Linux 系统自带的 `tar -xf` 命令**。
> 不要用 Windows 资源管理器或 Python `tarfile` 在 NTFS 上直接解压——它们会把内核源码里的符号链接（例如 `arch/arm64/tools/syscall_64.tbl`）破坏掉，导致编译时报 `No rule to make target ... unistd_64.h`。

## 2. 获取内核源码

方式 A：直接使用本项目对应的 Linux 7.3.8 源码压缩包（`tar -xf linux-elish-7.3.8.tar` 解压到 ext4 目录）。

方式 B：从 SM8250 上游分支克隆 7.3.0 源码并使用 `vendor/xiaomi-elish-linux/scripts/build-kernel.sh`：

```bash
cd vendor/xiaomi-elish-linux
./scripts/setup-env.sh        # 安装工具链依赖
./scripts/build-kernel.sh     # 自动 clone 7.3.0-dev + 应用补丁 + 编译 Image/DTB/modules
```

## 3. 构建我们的 7.3.8 验证内核

此内核包含 RCpc 与 PAC 用户态指令软件模拟、禁用 initramfs 毒化卡死修复、CSOT 竖屏修正和 DRM GEM 适配，默认指向内置 `/dev/sda36`（标签 `linux`）。

```bash
python3 kernel/build/build-image-and-dtb.py \
  --source /path/to/linux-elish-7.3.8 \
  --apply-patches \
  --out ./out/kernel
```

成功后 `./out/kernel/` 里会生成：

- `Image`（ARM64 内核映像，开头偏移 56 处具有 `ARMd` 魔数）
- `sm8250-xiaomi-elish-csot.dtb`（CSOT 面板设备树）
- `sm8250-xiaomi-elish-boe.dtb`（BOE 面板设备树）
- `.config`（所用内核配置）

## 4. 打包临时测试 boot 镜像

如果你的内核 `CMDLINE` 已经开启 `CONFIG_CMDLINE_FORCE=y` 指向 `/dev/sda36`，可以直接打无外部 ramdisk 的镜像；如果需要早期用户态脚本挂载 `/dev/sda36` 后 `switch_root`，则用一个不含 `/init` 冲突的小 initramfs。

```bash
python3 tools/pack/pack-boot-image.py \
  --kernel ./out/kernel/Image \
  --out ./out/fydeos-elish-disk-boot.img
```

打包脚本**只生成文件**，不会触碰任何设备。

## 5. 临时启动（不刷写分区）

```bash
fastboot -s <你的序列号> boot ./out/fydeos-elish-disk-boot.img
```

如果连续启动失败后 ABL 报 `Load Error`，先执行 `fastboot -s <序列号> reboot bootloader` 重置引导器状态再重试。

### 重要提示：先确认根分区内容

`/dev/sda36` 上的 `/sbin/init` 必须是你确认能运行的初始化脚本。如果 `/sbin/init` 指向 `/sbin/elish-direct-init` 或自定义 Upstart，请先通过 OrangeFox ADB 只读检查 `/dev/sda36` 内容，不要直接盲刷。

### 编译内置 UFS 模块（若配置为 `=m`）

在已构建内核源码树上：

```bash
python3 kernel/build/build-ufs-modules.py \
  --source /path/to/linux-elish-7.3.8 \
  --out ./out/modules
```

会生成 `modules.tar.zst`，可解压放入根文件系统的 `/lib/` 目录。
