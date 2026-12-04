# 来源、整理范围与验证边界

本目录准备以独立的新仓库发布，源码来源为 S1 研究提交 `f8af9cbb465356305a765f36a824ba6442f61a7b`。原研究仓库及其 Git 历史不随此目录推送。研究工作树保持原状。

## 收录内容

- `qemu/`：补丁安装器、它声明的全部 11 个本地机型/设备 C 与头文件、无需固件的 profile 探针、最小单元测试与只读场景合同。
- `qarm.py`：profile 探针使用的 QMP/GDB RSP 辅助库。其相对位置与探针的导入保持一致。
- `scripts/`：仓库内下载校验和构建入口。所有临时内容在 `_scratch/` 或 `_deps/`。
- `deps.lock.json`：QEMU 9.2.4 源码归档与五个 S5 参考文件的固定来源、提交和 SHA-256。

为适应独立目录，补丁安装器仅调整了默认依赖目录与文档引用；profile 单元测试只调整临时目录到 `_scratch/`。机型 C/头文件、QMP/RSP 辅助库、实际 ARM 探针和场景判定逻辑保持来源版本。

## 外部依赖

S5 参考来源为 [LumiMod/s5-emulator 固定提交](https://github.com/LumiMod/s5-emulator/tree/0f6708bbc7342b26611816fbc85de5197825e092/qemu)：

- `apply_qemu_patches.py`：SP804 定时器扩展。
- `s5.c`、`s5-rtos.c`、`s5-rtc-peer.c`、`board-setup.h`：补丁安装器引用的共享设备与机型输入。

它们在构建时按摘要下载到忽略目录，未复制进本仓库的发布文件。QEMU 使用 [v9.2.4 源码归档](https://github.com/qemu/qemu/archive/refs/tags/v9.2.4.tar.gz)。QEMU 配置阶段可能另需其 Python 或子项目构建依赖。

保留已有 SPDX 和版权信息。QEMU 及外部 S5 文件沿用各自已有许可；没有为第三方文件重新指定许可，也没有把原厂固件包含进来。公开可见不等于另行授予所有文件统一的使用许可。

## 未收录内容

原厂更新包、解密后的组件、原始或候选 NAND/内存镜像、预编译 QEMU、完整 QEMU/S5 仓库、私有实验输出、日志、图片、交接记录、密钥/签名研究、实机安装及 USB 服务工具不在发布范围。旧 suite/regression 脚本还依赖未入 Git 的本地实验脚本，未作为可运行入口发布。

图形 HLE/Cairo、ABI 候选表和完整 GUI 重放配方也不在此最小构建目录。README 中关于它们的进度是来源提交的历史观察，不能据此承诺本目录能直接重现完整 GUI。

## 可重复验证

本次最小发布目录的独立构建和检查记录见 [验证说明](VALIDATION.md)。来源提交的完整研究测试范围比本仓库的最小测试范围更大；历史计数与本次结果分别列示。

## 进度依据

README 的历史状态取自来源提交中的 `notes/s1-rtos-profile-2026-12-04.md`、`notes/s1-qemu-closeout-2026-12-04.md`、`notes/s1-qemu-fidelity-2026-12-03.md` 和 `notes/s1-qemu-progress-2026-12-04.md`；这些本地研究记录不随仓库发布。S1 Linux 原厂 init、rcS 和两个跨核驱动初始化的历史证据另见来源提交的 `notes/s1-qemu-gui-checkpoint-2026-12-03.md`；最新候选保存的 CPU3 用户态 init 状态也已只读核对。共享 S5 设备后端不表示 guest 使用 S5 固件。

来源记录区分了原现场、旧二进制重放和新候选重放：新候选到达地区确认/日期编辑后，026/027 的 CENTER 释放/重采样仍失败。后续配方已经改为遇到异常即终止，但没有再跑完整 GUI；因此不能把配方安全修复写成 GUI 修复。RTC 持久化、最终画面身份、完整 IRQ 回归及真实图形/APU/DSP 均未验收或未实现。
