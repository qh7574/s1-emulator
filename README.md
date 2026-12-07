# LUMIX S1 QEMU 研究虚拟机

> **项目仍在开发，尚未完全完成。** 当前可用于固定实验配置下的有限启动烟雾测试，尚未完成可重复的完整启动基线验收。稳定可操作的原厂 GUI、完整相机功能和第三方固件正确启动的最终验收仍未完成。

本次同步研究主线提交 `efc4ce07a6817e5917df5175641512dea65f248a`（2026-12-07），保留虚拟机模型、维护补丁、可独立使用的证据判定模块和无固件测试。官方固件、密钥、NAND/内存镜像、预编译 QEMU 和私有实验记录不随仓库发布。

## 当前进度

| 部分 | 已实现或已验证的范围 | 尚未覆盖 |
| --- | --- | --- |
| S1 RTOS / Linux | 提供四核 `s1-rtos` 协同启动研究机型及独立单核 `s1-linux`；原厂链已有 S1 Linux 用户态 init、rcS 与跨核驱动初始化的历史运行证据 | 完整原厂服务、硬件行为及稳定整机启动仍未全部验收 |
| PCIe / NVMe | 显式启用的 DesignWare 适配、AXI 相对配置/内存窗口、DBI 字节访问、零 PCI BAR 地址和 NVMe 单向量 MSI 支持已加入维护源码 | 模拟介质与实验链路行为，不代表真实存储卡、电气或时序保真 |
| VFP 上下文 | 已移除旧研究补丁的无条件访问放行，恢复 A/M-profile 检查；同一双用户任务 lazy-FP 回归在研究环境由 RED 转 GREEN，原厂 Linux 异常/save/reload 链有同轮记录 | 不证明全部历史响应头损坏或所有 pending 根因均已定位 |
| 严格存储启动 G2 | 研究记录共 25 次实际冷启动，关闭后存储联合判定为 **16 PASS / 9 INCONCLUSIVE / 0 FAIL_CONFIRMED**；最新第25轮 G2 PASS | 这些是不同诊断 hook 的累计结果，不能当作完整启动成功率或同配置连续十轮 |
| 设置界面 G3 | 较早诊断轮生成的地区/时区选择页已被独立确认；最新第25轮在首次按键前 readiness 超出预算后停止，没有按下 CENTER | 地区 Set、日期保存、拍摄 HUD 尚未在当前路线闭环；不能把不同轮的状态拼成一次成功 |
| 完整基线 G4–G7 | 已有事务配对、输入释放、同轮文件身份、三态和系列门禁的宿主测试 | **完整单轮 PASS 仍为0，正式冻结后连续十轮尚未开始，第三方接入最终验收未完成** |

上述冷启动和原厂运行数字来自研究仓库的封存记录，本次公开同步没有重跑原厂固件。另有一次 QEMU 创建前的宿主失败单独计数。详细关卡、前沿与历史证据边界见 [进展记录](docs/PROGRESS.md)；公开源码的实际构建与测试结果见 [验证记录](docs/VALIDATION.md)。

S1 RTOS 与 Linux 的固件研究对象均来自 S1。`s1-rtos` 的 CPU3 可在原厂协同链中运行 Linux；`s1-linux` 是另一条独立 Linux 研究入口，不必另起该机型才能在协同链中运行 Linux。RAM 配置属于实验地址空间，真机物理容量仍未验证。

## 公开代码范围

- `qemu/`：机型与设备模型、QEMU 补丁、无固件的 profile/PCIe/NVMe 探针，以及对应宿主测试。
- `s1_boot_evidence.py` 与 `s1_baseline_contract.py`：配对原请求/响应，保守判定 `PASS`、`FAIL_CONFIRMED`、`INCONCLUSIVE`；缺事务、旧图、错 context、跨 case 拼接及不完整系列不得冒充通过。
- `s1_checkpoint_contract.py`、`s1_key_route.py`：场景、原扫描释放和路由 readiness 检查；校验观察证据，不强写 guest 状态。
- `s1_arm_mmu_evidence.py`、`s1_kernel_log.py`、`s1_startup_trace.py`：供外部已拥有的暂停 VM 集成的底层观察模块。它们本身不是完整启动入口，使用原厂地址时仍须校验外部固件版本。

完整 owner 启动包装、GUI/Cairo 参考实现、ABI 表和最新 supported51 等临时诊断仍依赖研究环境，未作为可直接运行的公开入口提供。宿主合成正例和单元测试通过不代表真实原厂 case 已通过。公开原始源码来源、少量布局适配及未收录工具见 [来源说明](docs/SOURCES.md)。

## 构建环境

推荐 **Ubuntu 24.04 / WSL2 Ubuntu 24.04、Python 3.12+、GCC、Ninja**。Windows 宿主请在 WSL2 的 Linux 文件系统目录中构建。需要网络下载 QEMU、固定参考源码和 QEMU 自身构建依赖；编译无需相机固件。

```bash
sudo apt-get update
sudo apt-get install -y build-essential python3 python3-venv ninja-build \
  pkg-config libglib2.0-dev libpixman-1-dev zlib1g-dev libfdt-dev git curl \
  binutils-arm-none-eabi
```

在仓库根目录运行：

```bash
python3 scripts/fetch-deps.py
bash scripts/build.sh
```

下载器按 `deps.lock.json` 校验 SHA-256，QEMU 固定为 **9.2.4**。下载位于 `_deps/`，解压、构建和测试位于 `_scratch/`，均被 Git 忽略。构建无需 root，不执行 `ninja install`；输出为 `_scratch/qemu-9.2.4/build/qemu-system-arm`。可用 `S1_BUILD_JOBS=8 bash scripts/build.sh` 限制编译并行度。

首次配置可能联网获取 QEMU 自身的 Python/子项目构建依赖。已有研究源码树应先单独备份；本仓库构建入口只处理当前 checkout 内的下载源码。

## 无固件验证

宿主测试需 `cc`；PCIe/NVMe 探针还需 `binutils-arm-none-eabi`。每次探针必须使用全新的输出目录。

```bash
mkdir -p _scratch/tmp
export TMPDIR="$PWD/_scratch/tmp"
export PYTHONDONTWRITEBYTECODE=1
python3 -B -m unittest discover -s qemu -p 'test_*.py' -v
QEMU="$PWD/_scratch/qemu-9.2.4/build/qemu-system-arm"
python3 -B qemu/s1_machine_profile_test.py --qemu "$QEMU" --out "$PWD/_scratch/profile-01"
python3 -B qemu/s1_pcie_test.py --qemu "$QEMU" --out "$PWD/_scratch/pcie-01"
python3 -B qemu/s1_pcie_aperture_test.py --qemu "$QEMU" --out "$PWD/_scratch/aperture-01"
python3 -B qemu/s1_pcie_aperture_test.py --qemu "$QEMU" --control --out "$PWD/_scratch/aperture-control-01"
python3 -B qemu/s1_pcie_aperture_test.py --qemu "$QEMU" --bar 0 --out "$PWD/_scratch/aperture-zero-bar-01"
python3 -B qemu/s1_nvme_admin_test.py --qemu "$QEMU" --out "$PWD/_scratch/nvme-msix-01"
python3 -B qemu/s1_nvme_admin_test.py --qemu "$QEMU" --interrupt msi --enable-msi \
  --out "$PWD/_scratch/nvme-msi-01"
python3 -B qemu/s1_nvme_admin_test.py --qemu "$QEMU" --interrupt msi --expect-no-msi --out "$PWD/_scratch/nvme-no-msi-01"
python3 -B qemu/s1_nvme_admin_test.py --qemu "$QEMU" --interrupt msi --enable-msi --mask-then-unmask --out "$PWD/_scratch/nvme-masked-01"
```

这些探针实际执行自建 ARM 程序，使用新生成的合成 NVMe 介质；不加载官方固件或研究 NAND，不连接既有 VM。profile 校验内存隔离/别名、128 MiB 高内存、四核和默认夹具关闭状态；PCIe/NVMe 校验地址窗口、访问宽度、DMA 和中断链。它们通过只证明已覆盖的研究模型契约。

PCIe 为显式实验选项（`S1_PCIE=1`）；AXI 相对窗口需 `S1_PCIE_CFG_WINDOW=1`，NVMe 单向量 MSI 需设备属性 `x-msi=on`。探针会按案例设置环境。模拟 PHY/APU、UART 响应、frame/LCD 输入及软件图形替代须在各自实验 profile 中明确声明；真实 DSP/GPU/传感器和完整硬件时序不在已验证范围内。

## 固件、密钥与外部引用

本仓库不收录或分发官方固件、解密后的 loader/program/rootfs 或 NAND/内存镜像。**本项目不提供任何密钥。** 构建脚本不会下载相机固件或密钥，相关资料仅列引用位置：

- [Panasonic DC-S1 官方固件下载页](https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/ff/dl/s1.html)：研究基线为 S1 V2.4。
- [LUMIX 第一代固件密钥指南](https://github.com/qh7574/lumix-gen1-fw-key-guide)：密钥相关说明。

运行原厂链需要自行提供匹配且身份明确的外部输入；未知或重定位过的第三方镜像不能直接借用原厂地址、键调用或 TCB 假设。当前有限虚拟 smoke 结果不能作为实体相机结论或完整第三方启动认证。

## 来源与许可

除另有声明外，本项目原创代码采用 **GNU General Public License v2 或后续版本（`GPL-2.0-or-later`）**，完整协议见 [LICENSE](LICENSE)。第三方代码及上游衍生内容继续遵循各自的版权和许可声明；本授权不涵盖官方固件、密钥或其他外部输入。

- [QEMU 9.2.4](https://github.com/qemu/qemu/tree/v9.2.4)：遵循其原有许可证。
- [LumiMod/s5-emulator](https://github.com/LumiMod/s5-emulator)：固定参考源码的提交和摘要见 `deps.lock.json`。
- 保留已有 SPDX 与版权声明，不为第三方内容重新指定许可。源码同步说明见 [SOURCES](docs/SOURCES.md)。
