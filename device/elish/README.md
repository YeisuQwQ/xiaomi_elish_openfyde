# elish 设备资料

`elish` 是 Xiaomi Pad 5 Pro Wi-Fi 的设备代号。本目录记录面向该型号的设备树和硬件假设。

当前验证环境使用 Qualcomm SM8250、CSOT 屏幕、QCA6390 无线网卡和内置 UFS `linux` 分区。BOE 面板版本与 CSOT 版本不能混用，构建前必须确认面板型号和设备树选择。

设备树来源和 Linux 内核版本必须匹配。不要直接把其他小米平板型号的 DTB、触摸节点或分区参数复制到本设备。
