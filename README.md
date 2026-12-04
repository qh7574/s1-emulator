# LUMIX S1 QEMU 研究虚拟机

> **项目仍在开发，尚未完全完成。** 当前是 Panasonic LUMIX DC-S1 的部分硬件模型与固件启动研究环境。完整相机启动、稳定可操作的原厂 GUI 和拍照/录像功能尚未完成。

本仓库从研究提交 `f8af9cbb465356305a765f36a824ba6442f61a7b` 整理，只保留构建 QEMU 研究机型所需的源码、补丁、构建入口和最小验证工具。目录整理不改变机型 C 实现；第三方源码按固定版本下载，不包含原厂固件、解密组件、NAND/内存镜像、预编译 QEMU、运行日志或个人交接记录。

## S1 RTOS 与 S1 Linux 的迁移状态

固件研究对象已经是 **S1 的 RTOS 与 S1 的 Linux**，并非在运行 S5 固件。当前构建同时提供 `s1-rtos` 和 `s1-linux`：前者是四核 RTOS/协同启动研究机型，后者是独立的单核 Linux 侧研究机型。保留 `s5-rtos` / `s5-linux` 是为了共享设备实现和兼容回归，不能据这些名称把固件来源判断为 S5。

两种运行路径的验证范围不同：

- **原厂协同启动路径**：S1 原厂 loader/program 已运行，CPU3 已实际进入 S1 Linux 用户态 `/sbin/init`。最新 `s1-rtos` 候选的历史重放也保存了该状态（PC `0x11aa0`、USR 模式），不是只有内核地址或机型注册证据。此前完整观测还确认原厂 rcS 执行、`cpu_iccdrv` 与 `cpu_icsmdrv` 初始化返回 0；这不等于所有 ICC 应用命令或相机服务均已通过。
- **独立 Linux 路径**：`s1-linux` 提供单核 Linux-half 研究入口；早期实验曾使用调整后的设备树、根文件系统和启动脚本。不能把这些早期调整误写为后来原厂协同启动路径的必要条件，后者已有原 DTB、原 SquashFS、未修改 init 的实际执行记录。

最新拆分完成的是明确的 S1 板级 profile 与内存默认配置。完整硬件行为、稳定 GUI、RTC 保存等验收仍未完成；原共享启动入口也没有被自动替换。

因此，准确状态是“**已具备 S1 RTOS 与 S1 Linux 专用研究机型及运行成果**”，不是“整个相机软件与硬件模拟已经全部迁移验收完成”。本仓库收录两种机型的构建源码；不收录外部固件及 Linux/GUI 的私有启动配方。

## 当前进度（截至 2026-12-04）

| 部分 | 已实现或已观察到的结果 | 边界 |
| --- | --- | --- |
| 独立 S1 RTOS 机型 | 可显式选择 `s1-rtos`，共享既有 S5 设备后端；四核 Cortex-A7；默认独立高低 RAM 与 `0x1f0000000` 起的 128 MiB 高内存区域 | 实验地址空间布局，不代表已测定真机 RAM 容量；S5 兼容机型保留 |
| S1 Linux 侧适配 | `s1-linux` 已提供；原厂协同链的 CPU3 已执行 S1 原厂 init，历史观测确认 rcS 与两个跨核驱动初始化成功 | 不能等同于完整服务、ICC 命令往返及相机外设全部可用；本次发布构建未重跑固件链 |
| 启动与存储模型 | NAND MMIO、boot FIFO、boot remap、DDR/PHY/APU 研究模型已实现 | PHY/APU 等合成夹具需显式启用；未实现真实 DSP/APU 指令、NAND ECC/时序/磨损 |
| 原厂固件启动研究 | 在私有输入与显式夹具下，原 loader/NAND 曾自然加载到 S1 program 入口；新候选到达地区确认、Clock Set 提示和日期编辑的场景检查点 | 这是此前研究记录，不是默认无夹具整机启动通过；本仓库不包含固件或完整 GUI 重放配方 |
| 原厂 GUI 路径 | 已有软件图形替代与原厂图形调用观察记录 | 不能当作真实 GPU/显示扫描输出，尚未验收稳定完整菜单或拍摄主界面 |
| 日期保存流程 | 此前新候选的 GUI 重放在请求 026/027 的 CENTER 释放/重采样阶段失败 | RTC 时间持久保存与画面身份尚未验收；后续重放器修复后未重跑完整 GUI |

本次整理后的最小目录已在独立 WSL/ext4 环境完成 QEMU 9.2.4 编译，主机测试 **9/9**、实际 profile **4/4 案例、86/86 检查**通过；这是本次构建验证，与下列来源提交的历史研究测试分开。环境、命令及未覆盖范围见 [本次验证记录](docs/VALIDATION.md)。

此前在原研究环境的验证记录包括：主机单元套件 **25/25**、QEMU profile **4/4 案例、86/86 检查**、NAND MMIO **6/6 案例、102/102 检查**，以及 S5/S1 的 boot FIFO 定向检查。这些计数属于不同测试范围，不能相加成整机或 GUI 完成率。本仓库只保留其中可独立使用的补丁、场景合同和 profile 验证子集；原始私有运行材料未随仓库发布。

下一步仍需解决 CENTER 释放/重采样，完成 GUI 稳定重复、画面身份及 RTC 持久化验收；历史 IRQ park 问题也未闭环。

## 构建环境

推荐 **Ubuntu 24.04 / WSL2 Ubuntu 24.04、Python 3.12+、GCC、Ninja**。Windows 宿主请在 WSL2 内运行构建。需要网络下载 QEMU、固定版本 S5 参考文件及 QEMU 自身构建依赖；编译不需要相机固件。

```bash
sudo apt-get update
sudo apt-get install -y build-essential python3 python3-venv ninja-build \
  pkg-config libglib2.0-dev libpixman-1-dev zlib1g-dev libfdt-dev git curl
```

在仓库根目录运行：

```bash
python3 scripts/fetch-deps.py
bash scripts/build.sh
```

下载器根据 `deps.lock.json` 验证文件 SHA-256；QEMU 固定为 **9.2.4**，S5 参考文件固定到 `LumiMod/s5-emulator` 的指定提交。所有下载、解压、构建及测试临时文件都在仓库的 `_deps/`、`_scratch/` 下，均不进入版本管理。构建不会执行 `ninja install`，也不需要 root；输出为 `_scratch/qemu-9.2.4/build/qemu-system-arm`。

首次配置如需下载 QEMU 自身的 Python/子项目依赖，须保持网络可用。请在全新的 Linux 文件系统目录中构建；Windows 挂载盘的符号链接或权限限制可能妨碍编译。

## 最小验证（不需要固件）

```bash
mkdir -p _scratch/tmp
export TMPDIR="$PWD/_scratch/tmp"
export PYTHONDONTWRITEBYTECODE=1
python3 -B -m unittest discover -s qemu -p 'test_*.py' -v
python3 -B qemu/s1_machine_profile_test.py \
  --qemu "$PWD/_scratch/qemu-9.2.4/build/qemu-system-arm" \
  --out "$PWD/_scratch/profile-check-01"
```

profile 探针执行真实 ARM store，检查 S1/S5 的高低地址隔离/别名、高内存首末端、四核和默认夹具状态。每次必须使用全新的输出目录；它只创建并清理自己的测试虚拟机。测试通过说明对应研究模型符合已覆盖契约，不代表原厂 GUI 或整机启动完成。

## 固件、密钥与外部引用

本仓库不收录或分发官方固件、解密后的 loader/program/rootfs 或 NAND/内存镜像。**本项目不提供任何密钥。** 构建脚本只下载 QEMU 和五个 S5 参考源码文件，不会下载相机固件或密钥。相关资料仅在此列出引用位置：

- [Panasonic DC-S1 官方固件下载页](https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/ff/dl/s1.html)：S1 固件的官方来源；研究基线为 S1 V2.4。
- [LUMIX 第一代固件密钥指南](https://github.com/qh7574/lumix-gen1-fw-key-guide)：密钥相关说明。

编译和上述 profile 测试无需原厂固件。运行原厂启动链则需要自行提供匹配的 loader、program、NAND 等输入，并明确配置所需夹具；本仓库没有提供一键完整相机启动入口。GUI 重放还依赖未纳入此最小构建仓库的图形辅助模块、ABI 数据与实验配方。

模型中的未知 MMIO 和合成响应不应解释为已实现真实相机硬件。

## 来源与许可

- [QEMU 9.2.4](https://github.com/qemu/qemu/tree/v9.2.4)：遵循其原有许可证。
- [LumiMod/s5-emulator](https://github.com/LumiMod/s5-emulator)：构建时下载固定提交的五个必要参考文件；来源和摘要见 `deps.lock.json`。
- 本仓库已有源文件的 SPDX 与版权声明保持原样；未为第三方内容重新指定许可证。详细来源和发布范围见 [来源说明](docs/SOURCES.md)。
