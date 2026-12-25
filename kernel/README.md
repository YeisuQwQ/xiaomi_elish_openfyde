# 内核构建

内核源码本身不放在仓库中。请使用 Linux 7.3.8 源码树，并把设备专用改动以补丁或清晰的提交方式保存在仓库中。

环境变量：

```bash
export ARCH=arm64
export LLVM=1
export CROSS_COMPILE=aarch64-linux-gnu-
export ELISH_KERNEL_SOURCE=/path/to/linux-elish-7.3.8
```

`build/build-image-and-dtb.py` 用于构建 Image 和 CSOT DTB；`build/build-ufs-modules.py` 用于构建 UFS 模块。它们只执行编译，不执行刷写。

构建前检查配置中至少包含显示、触摸、ath11k、UFS Qualcomm 和 QCA6390 供电时序相关选项。内核源码修改涉及 arm64 异常处理、初始化回收和设备树时，必须在真实设备上重新验证。
