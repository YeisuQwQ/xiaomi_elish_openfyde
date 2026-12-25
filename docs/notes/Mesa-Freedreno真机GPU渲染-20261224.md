# elish R150：自编 Mesa Freedreno 在主线内核上的真机 GPU 渲染验证

日期：2026-12-24。设备：小米平板 5 Pro 11" Wi-Fi `elish`（SM8250，A650，CSOT）。**这是 GPU/用户态渲染链路的真机验证里程碑，仍不是 Ash/Chromium 桌面。** 全程仅单次 `fastboot boot` 和 OrangeFox ADB 只读 pstore；没有刷写、擦除、改槽位或改动 boot/ESP/Android userdata。

## 真机结果（runtime-report-20261224-114620）

`console-ramoops-0`（8,986 字节）是自写 `/proc/e04mark` 缓冲，启动和探针完成后由 PID 1 自动 `reboot bootloader` 回 Fastboot（`capture.json` 中 `final_fastboot=true`，耗时约 14 秒）。`pmsg-ramoops-0` 为 OrangeFox 附带混杂日志。

关键结果：

```
S04 CHECK exited=1 status=0 signal=0 timed=0 bytes=617
S04 CHECK OUT gbm_backend=drm
S04 CHECK OUT argb8888_scanout_render supported=1 allocated=1
S04 CHECK OUT system_egl=1 version=1.5 error=0x3000
S04 CHECK OUT dmabuf_import=1 native_fence=1
S04 RENDER exited=1 status=0 signal=0 timed=0 bytes=1695
S04 RENDER OUT R gbm_backend=drm
S04 RENDER OUT R EGL 1.5 vendor=Mesa Project
...
S04 RENDER OUT R CFG idx=36 vid=0x34325258 rgb=8/8/8 a=0 surf=0x4 render=0x4d
S04 RENDER OUT R window surface created
S04 RENDER OUT R GL vendor=freedreno
S04 RENDER OUT R GL renderer=FD650
S04 RENDER OUT R GL version=OpenGL ES 3.2 Mesa 25.0.7
S04 RENDER OUT R GL GLSL=OpenGL ES GLSL ES 3.20
S04 RENDER OUT R PIXEL center=64,128,191,255 err_clear=0x0 err_read=0x0
S04 RENDER OUT R FULL nonzero=4096 right=4096 of 4096 err=0x0
S04 RENDER OUT R SWAP eglSwapBuffers=1 err=0x3000
S04 RENDER OUT R FRONT bo=64x64 stride=256 format=0x34325258 fd=7
S04 RENDER OUT R FRONT map=ok stride=256
S04 RENDER OUT R FRONT pixel=191,128,64,0
S04 RENDER OUT R DONE
```

含义（仅限此探针的场景）：

- `renderer=FD650`、`GL vendor=freedreno`：GPU 实际由 Mesa Freedreno Gallium（msm 内核驱动）驱动，而不是 llvmpipe/软件回退。
- 64×64 窗口 surface 创建成功；`glClearColor(0.25,0.5,0.75)` 的期望 8-bit 值为 (64,128,191,255)，`glGetError` 清零，`glReadPixels` 读回 4096/4096 像素全部落在期望范围；EGL 窗口路径走的是 `gbm_surface`。
- `eglSwapBuffers=1` 成功，`gbm_surface_lock_front_buffer` 返回 64×64、stride 256、format `XRGB8888` 的 BO，`gbm_bo_map` 成功，映射后首像素字节为 B,G,R,X=(191,128,64,0)，与 RGBA 读回颜色一致。
- 这证明 **主线内核（跳过 `free_initmem` 的诊断构建）＋自编 Mesa Freedreno 用户态＋A650 硬件** 的 GBM/EGL/GLES2 渲染与扫描输出 BO 路径在真机上可用；没有证明显示控制器的原子 KMS 翻转、Weston/Ash 或 Chromium UI 的渲染。
- 输出中的 `libGL: Can't open drirc`、着色器缓存权限提示是诊断 initramfs 最小环境的噪声，不影响上述结果；`CHECK exited=1 status=0` 中 `exited=1` 仅表示 `WIFEXITED` 为真，退出码是 `status=0`。

## 背景：为什么必须换用户态库

- 之前真机报告（`runtime-report-20261224-100525`）：主线 `msm` 驱动下 `/dev/dri/card0`、`/dev/dri/renderD128` 均存在（driver=msm 1.13），但 FydeOS 自带 `libminigbm.so`（0.0.1-r775）字段中只有 virtio/vmwgfx/i915/radeon/amdgpu/panfrost/rockchip 等后端，没有 msm/freedreno 后端，`gbm_create_device failed errno=0`。libgallium-26.1.8 中也只有 `kgsl: driver missing` / `msm: driver missing` 字符串，非有效 Freedreno。
- 因此用官方 R150 ARM64 SDK（clang 21、sysroot glibc 2.41）交叉编译了 Mesa 25.0.7（Debian 源镜像）：`meson setup ... -Dgallium-drivers=freedreno -Dvulkan-drivers=freedreno -Dfreedreno-kmds=msm -Dplatforms=[] -Dglx=disabled -Degl=enabled -Dgles2=enabled -Dgbm=enabled -Dllvm=disabled`，`ninja -j8` 共 1343 步全部成功。源码/构建在 `/home/yeisu/chromaos-port/gpu-usermode-r150/{mesa-25.0.7,build-mesa}`。
- 打包进 initramfs：`libgallium-25.0.7.so`（18.26MB，装为 `usr/lib64/dri/msm_dri.so` 和 `freedreno_dri.so` 符号链接）、`dri_gbm.so`（放 `/usr/local/lib/gbm/`）、`libgbm.so.1.0.0`、`libEGL.so.1.0.0`、`libGLESv2.so.2.0.0`、`libdrm/libexpat/libz/libzstd/c++/gcc_s` 等依赖；子进程环境设置 `GBM_BACKENDS_PATH=/usr/local/lib/gbm` 与 `MESA_LOADER_DRIVER_OVERRIDE=msm`。initramfs gzip 约 7.8 MB。Turnip Vulkan 已编译出 `libvulkan_freedreno.so` 但未打包（不用于本轮验证）。

## 诊断内核构建：跳过 `free_initmem()` 的原因

- 在更早的带心跳内核实测（`elish-r150-recovery-builtin-20261224-111725`）：pstore 中有 `E04 LATE-INITCALL ok`、`E04 K AFTER-BASIC-SETUP`、`E04 K AFTER-WAIT-INITRAMFS`、`E04 K AFTER-RUN-INIT-SETUP`、`E04 K BEFORE-ASYNC-SYNC`，但没有写入 `AFTER-ASYNC-SYNC`。结合源码位置，确认卡点在 `async_synchronize_full()` 之后、`kernel_init()` 执行 `free_initmem()`/只读标记这一段（之前 S04 未出现是卡在 `free_initmem` 附近而非 GBM/EGL）。
- 本轮把 `init/main.c` 中 `kernel_init()` 内的 `free_initmem();` 调用去掉，改为写入 `E04 K SKIP-FREE-INITMEM-DIAG`；其他细节心跳（`kprobe_free_init_mem`、`ftrace_free_init_mem`、`kgdb_free_init_mem`、`exit_boot_config`、`mark_readonly`、`pti_finalize`、`rcu_end_inkernel_boot`、`do_sysctl_args`、`BEFORE-RUN-INIT`）都保留。在真机上由此顺利进入 S04，完成 GPU/EGL 与渲染验证并自动 `reboot bootloader`。
- **这只证明诊断构建可以绕过 `free_initmem()` 的阻塞**；根因（为什么主线内嵌大 initramfs 时释放 init 段会卡住，和设备/内存布局/大 `.init.ramfs` 是否有关）尚需继续定位，不能用“删掉 free_initmem()”作为最终修复，更不能在未评估的情况下量产化。正常主线应保留该函数并找到真因（可能涉及 `vunmap_range(__init_begin, __init_end)`、`free_reserved_area` 的大段 page 释放、或内嵌 initramfs 占用 `.init` 空间后的布局影响）。

## 关键机器可复现产物

- 最终有效渲染探针包：`E:/elish-notes\elish-r150-cable\mesa-probe-_9_l4asb\elish04-mesa-render2-TEMP-ONLY.img`，58,105,856 字节，SHA-256 `22ab388b630fdb2a56d293a8ab80c17a163d6a4d32319871e595338d4666cd87`；内核 50,319,872 字节 SHA-256 `9a7a1329757cb553e647e22cda14a73438b146ac85428f00d861162578d3f3d6`；initramfs gzip 7,775,511 字节 SHA-256 `70afefc31ce1bc29ed409eb5bbf5d30ecbddd3668f5a229d4863d309166ebd70`。与 AOSP mkbootimg 重建逐字节一致。
- 证据目录：`runtime-report-20261224-114620`（主证据，渲染成功）；`runtime-report-20261224-114005`（第一次渲染探针，证实 native visual id 不匹配导致 EGL_BAD_MATCH）；`runtime-report-20261224-113201`（GBM/EGL 初始化通过）；`elish-r150-recovery-builtin-20261224-111725`（心跳定位 free_initmem 阶段）。
- 相关源码/脚本：`E:/elish-notes\elish04_render_probe.c`、`elish04_slim_init.c`、`elish04_mesa_probe_build.py`、`elish04_slim_kernel_build.py`、`elish04_pack_image.py`；Mesa 源码和构建在 WSL `/home/yeisu/chromaos-port/gpu-usermode-r150/`。

## 仍未完成 / 下一步

1. **根因修复 `free_initmem()` 卡住**：不要长期跳过。需要定位为何释放 `__init_begin..__init_end`（大 `.init.ramfs` + 内核约 50MB Image）会卡住；对比非 Mesa 精简内核（跳过 free_initmem 也正常）与正常主线启动日志；可能是 `vunmap_range` 与大 initramfs 的问题。最终构建必须保留正常 `free_initmem()`。
2. **真实桌面**：当前只有最小 initramfs 的 GPU 探针，没有 FydeOS ChromeOS 系统服务、STATE/vTPM、会话、Ash。下一步需在保留完整 FydeOS rootfs 的前提下把 Mesa Freedreno 库装入 rootfs（替换自带缺 msm 后端的 minigbm/Mesa），验证 Chromium 的 GPU/EGL 初始化与 Ash 桌面；离屏与窗口 surface 成功只是基础。
3. 其他既有问题仍需处理：ADC/PMIC SPMI 探测失败、CPU7 OPP 电压告警、GPU devfreq cooling 注册失败、DSI PLL warning（虽能输出 fbcon）、触控固件首轮加载路径需要包含 `novatek/nt36523-csot.bin`（精简包已补）。外接小米触控板 `MCU disconnected: input withheld` 未解决，不依赖 OTG/U 盘。

## 设备状态

平板在最终采集后自动回到 Fastboot：`2962914c`、`product: elish`、`current-slot: a`（capture 中 `final_fastboot=true`）。本轮全部为临时 `fastboot boot` 与 OrangeFox ADB 只读，未改变分区或引导槽。
