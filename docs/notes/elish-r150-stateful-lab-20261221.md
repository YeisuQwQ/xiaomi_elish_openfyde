# elish R150 启动隔离验证

本轮只在 Debian WSL 的 QEMU `virt` 中启动实验镜像，不连接或写入平板。以 Cortex-A76 为主要测试模型，`max` 仅为指令集对照。模拟器只接一块新建 GPT 文件盘，开启快照，不直通 USB、宿主磁盘或 TPM。所有下文的 `sda` 在 QEMU 中均为虚拟文件盘；实机证据单独列出。

| 实验 | 结果 |
| --- | --- |
| 原内核、原 `rootdev`，根为第 36 分区 | 内核已挂载 `259:0`；旧 `rootdev` 没找到根所在的整盘；两组均未进入 STATE 挂载。 |
| 原内核、原 `rootdev`，两组临时用第 3 分区 | 根盘识别恢复。`switch` 组报非 ext4；4 GiB ext4 `STATE` 组报缺少 `QFMT_V2`。内核原先已有 `CONFIG_QUOTA=y`。 |
| 重编的 `rootdev`、配额内核，根恢复为第 36 分区 | 两组都确认根是 `/dev/sda36`、父盘 `/dev/sda`。`switch` 组复现 `self_repair`；专用 `STATE` 组实际从 `/dev/sda1` 读写挂载 ext4，日志明确是 `Quota mode: journalled`，没有进入 `self_repair`。 |
| 上述修正加虚拟 TPM 驱动，原始 OpenSSL，Cortex-A76 | 专用 `STATE` 仍然挂载成功。模拟器执行原版 OpenSSL 的 `BIO_new_ex` 中 `stlur` 时触发 SIGILL；随后 TPM 不可用，系统请求重启。 |
| 同一份虚拟磁盘和内核，只换 QEMU `-cpu max` | TPM 上线，`/var` 和 `/home/chronos` 由 `/dev/mapper/encstateful` 挂载，Upstart 报 `started ui`。150 秒测试窗口内未重启，但 Chrome 两次收到信号 5，且虚拟机没有显示设备，不代表桌面可用。 |
| Cortex-A76，加 ARMv8.2-A 重编的 OpenSSL 3.2.1 | TPM 上线，`/var` 与 `/home/chronos` 已从加密卷挂载，达到 `started ui`，200 秒窗口内无自修复重启。随后原版 Chrome 本体及多个服务仍发生 SIGILL，桌面并不可用。 |

## 证据

- [根分区 36、旧版根盘识别日志](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-pucl7d5r/layout-state/serial-cortex-a76.log#L353-L407>)。
- [原内核缺配额格式](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-w7o4obst/layout-state/serial-cortex-a76.log#L409-L427>)；[隔离内核配置差异](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/kernel-quota.Qe4BgsOJ/config.diff>)。
- [第 36 分区修复后两组对照](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-1cwuj1hf/boot-cortex-a76.json>)；[专用 STATE 挂载及 TPM 不可用](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-1cwuj1hf/layout-state/serial-cortex-a76.log#L404-L447>)。
- [Cortex-A76 的 OpenSSL 非法指令和重启](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-jaryqllm/layout-state/serial-cortex-a76.log#L451-L510>)；[`max` 对照的加密目录挂载](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-jaryqllm/layout-state/serial-max.log#L587-L593>)、[UI 事件和随后 Chrome 失败](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-jaryqllm/layout-state/serial-max.log#L698-L741>)。
- [重编 OpenSSL 后 Cortex-A76 的最终启动证据](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-kfsvrfq4/boot-cortex-a76.json#L7-L50>)：保留原有 5,437 个 libcrypto 和 574 个 libssl 版本化导出；原发行版证书拒绝列表补丁已保留，正常证书通过、被列入的样本被拒绝。通过目标 CPU 的 SHA-256 功能校验。这是隔离测试版，不是 OpenSSL 安全升级或生产验收。[构建与 ABI 检查](<E:/AI2/tmp/build_elish_lab_openssl.sh>) · [证书策略检查](<E:/AI2/tmp/check_elish_lab_openssl_policy.py>)。
- [rootdev 源码补丁](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/rootdev-fixed.LPoOf56x/rootdev-dynamic-devt.patch>)：仅在默认 sysfs 查询找不到时按设备号查询 `/sys/dev/block`，并读回核对设备号；没有硬编码 `sda` 或分区号。原有 9 个公开 ELF 符号和 SONAME 保留。
- [实机 recovery 取回的日志](<E:/AI2/tmp/elish-r150-recovery-20261221-222707-884/pstore/pmsg-ramoops-0#L33-L58>)、[实机分区标签](<E:/AI2/tmp/elish-r150-recovery-20261221-222707-884/recovery-partition-labels.txt>)。Recovery 记录的父盘设备号为 `8:0`，根分区为 `259:20`，与 [R150 原版 rootdev 的同 major 限制](https://chromium.googlesource.com/chromiumos/third_party/rootdev/+/9c3929cc9f7b9d3fd11783bff6f90ebd52847aaa/rootdev.c#175)吻合；真机普通启动的完整 `rootdev` 输出尚未采到。

## 真机门槛

- 不能只把修好的 `rootdev` 刷回去：现有 [早期扩容脚本](<//wsl.localhost/Debian/home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs/usr/sbin/expand-stateful-early.sh#L55-L59>)直接按根盘推导第 1 分区，不验证 `STATE` 名；[扩容程序](<//wsl.localhost/Debian/home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs/usr/sbin/expand-partition.sh#L83-L106>)可修改 GPT。真实第 1 分区是 `switch`，不是测试状态盘。
- 优先验证让根和专用 STATE 同处一块只供 FydeOS 使用的外置整盘。上机前必须证明现有受信任启动链具备选择该盘的临时方式，并隔离 Android 内盘写入。只另挂一个 ext4、把 STATE 指向 Android userdata、给 Android 分区改标签，均不满足要求。
- `clobber-state` 及 OTA 使用额外的 ROOT/KERN A/B 布局规则，不等同于 STATE 挂载。当前候选镜像原有 `SELINUX=permissive`，实验未再关闭安全检查，不将该镜像视为生产级安全配置。
- 实机 `crash_reporter` 的非法指令与约 64 秒重启发起者仍要分别处理；QEMU 中复现某个重启路径不等同于确认实机根因。

## 下一轮源码重编范围

最大阻塞是 Chrome 主程序本体。镜像版本 `150.0.7871.208` 与 [R150 ChromiumOS ebuild](https://chromium.googlesource.com/chromiumos/overlays/chromiumos-overlay/+/9177b46f65284774e9a6b32247764d14a8836343/chromeos-base/chromeos-chrome/chromeos-chrome-150.0.7871.208_rc-r1.ebuild) 相符；公开仓库 `git ls-remote` 已确认该 tag 对应同一个源码 pin `ecc01deb9f16701663d9e1874aeca96216406b5b`，但不能据此保证包含 FydeOS 的全部私有改动。本地现有 Chromium 工作树仅 checkout 了用于先前构建的 Rust 相关目录，没有完整的 R150 源码和匹配 SDK。

| 最终 Cortex-A76 的故障对象 | 已按原 ELF 对照的偏移和指令 |
| --- | --- |
| [Chrome 主程序](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-kfsvrfq4/layout-state/serial-cortex-a76.log#L1683-L1685>) | `0x6b018d4`，`stlur x8, [x20, #0x70]`，同一偏移反复 SIGILL |
| [libmojo](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-kfsvrfq4/layout-state/serial-cortex-a76.log#L699-L701>) | `0x10d1b4`，`stlur w8, [x19, #0x14]`，影响 Mojo 服务、iioservice、powerd |
| [GLib](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-kfsvrfq4/layout-state/serial-cortex-a76.log#L771-L773>) | `0xc056c`，`stlur w9, [x19, #0x8]`，gdbus 触发 |
| [libhwsec](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-kfsvrfq4/layout-state/serial-cortex-a76.log#L1105-L1107>) | `0xc81ec`，`stlur w0, [x19, #0x18]`，chapsd、cryptohomed 等触发 |
| [shill 本体](<//wsl.localhost/Debian/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-kfsvrfq4/layout-state/serial-cortex-a76.log#L958-L960>) | `0x2222f4`，`ldapur w8, [x8, #0x18]` |

下一轮需按同一基线成套构建 Chromium/Ash 和系统依赖，不以替换几份库或改写指令作为桌面验收；优先准备与 Chrome 版本匹配的源码和 ARM64 SDK，同时匹配 Mojo、GLib、libhwsec 和相关程序的 ABI。需要在带显示输出的隔离环境中确认登录画面与交互后，再考虑可撤销真机测试。
