# Robo-OS Imager (C#)

Robo-OS 的跨平台烧录工具，C# / .NET 10 + Avalonia。后端通过 `IFlashProvider` 插件化：内置 Rockchip / 写盘，外部插件可覆盖或扩展任意厂商与工具。

- 核心能力：**Rockchip maskrom 直刷**（内置 miniloader、eMMC/SD、清 QSPI）、**写 SD/USB 镜像**（解压 + 校验）。
- 插件：`process`（JSON 行协议，任意语言）与 `command`（manifest 声明命令模板，包装现成 CLI）。
- 跨平台：Linux + Windows（Windows 物理盘写入、UAC 提权）。
- 不含树莓派 OS 列表、在线下载、Pi Connect、定制等上游功能。

> 文档：[插件开发指南](docs/PLUGINS.md) · **[插件统一标准](docs/PLUGIN_STANDARD.md)** · **[烧录指南（SoC → 版型）](docs/FLASHING.md)** · [SoC 支持状态](docs/SOC_STATUS.md) · [架构说明](docs/ARCHITECTURE.md) · [版本与发布](docs/RELEASING.md) · [真实工具验证](docs/REAL_TOOLS.md) · [Windows 工具](docs/WINDOWS_TOOLS.md)

## 特性

- GUI（Avalonia）：**按 provider 动态生成页签与表单**，不是写死的固定页。
- CLI：脚本化 / CI 友好。
- 内置 `MiniLoaderAll.bin`（a.k.a. apiloader），Rockchip 流程无需外部 loader。
- 写盘支持 `.img` / `.img.xz` / `.img.gz` / `.zip`，写后回读 SHA256 校验。
- 附带 `99-rk-rockusb.rules`（Linux Rockusb 设备权限）。

## 插件统一标准

所有厂商后端都遵循**同一套标准**：**命令插件（原生工具）** + **资源插件（BootLoader 二进制）**，目标是「**选厂商 + 选 SoC 型号 + Armbian `.img` → 一键烧录**」，CLI 优先，Windows / Linux 原生。

- **两级选择**：先选厂商/平台，再选 **SoC 型号**（`socs`，650+ 条，去重 467 个，带筛选）；板型不显示，内部按 SoC 自动匹配 `deviceDefaults` 和 `boot/`。**100 个型号可用**（87 个内置 BL + 13 个直写），其余在界面标 `· 需 BL`。
- **命令插件**：`flash` 模式至少暴露 `device` + `image`；工具优先原生 CLI（非原生就 `patches/` 打补丁编成原生，或 vendor 官方 Windows exe）；设备 profile 自动决定用哪套 BL 与烧录步骤。
- **资源插件**：命令插件 `soc` 参数的附属，放 `boot/<soc>/` 或 `boot/<board>/*.bin`（BL / DA / FDL / miniloader / firehose / u-boot …），尽量都是 `.bin`；来源优先 `wentywenty/*` fork。

完整契约、字段校验、一致性清单与当前对齐表见 **[docs/PLUGIN_STANDARD.md](docs/PLUGIN_STANDARD.md)**；各平台工具/引导/流程见 **[docs/FLASHING.md](docs/FLASHING.md)**。

## 支持的平台 / 工具

内置或示例插件见 `examples/plugins/`；除 Rockchip（mock 验证）外均**未真机验证**，命令模板需按各工具文档核对。

| 平台 | 工具 | 协议 | 仓库 | 本项目 |
|---|---|---|---|---|
| Rockchip | rkdeveloptool | Maskrom/Loader | https://github.com/rockchip-linux/rkdeveloptool | 内置 provider + 进程插件 |
| Qualcomm | qdl | EDL/Firehose | https://github.com/linux-msm/qdl | `qcom`（进程插件） |
| Qualcomm | edl | EDL/Sahara | https://github.com/bkerler/edl | `qcom-edl`（命令插件） |
| MediaTek | mtkclient | BROM/Preloader | https://github.com/bkerler/mtkclient | `mtk`（进程插件） |
| MediaTek | mtk-flash | BROM/DA/Fastboot | https://github.com/grinn-global/mtk-flash | `mtk-genio`（进程插件） |
| Allwinner | xfel | FEL | https://github.com/xboot/xfel | `allwinner-xfel`（命令插件） |
| Allwinner | sunxi-fel | FEL | https://github.com/linux-sunxi/sunxi-tools | `allwinner-sunxi-fel`（命令插件） |
| NXP i.MX | uuu | SDP/Fastboot | https://github.com/nxp-imx/mfgtools | `nxp-uuu`（命令插件） |
| Amlogic | pyamlboot | USB BootROM | https://github.com/superna9999/pyamlboot | 用 `generic-command` 包装 |
| Raspberry Pi | rpiboot | USB Boot | https://github.com/raspberrypi/usbboot | `raspberry-rpiboot`（命令插件） |
| NVIDIA Jetson | tegrarcm | RCM | https://github.com/NVIDIA/tegrarcm | `nvidia-tegra`（命令插件，配 l4t_initrd_flash） |
| TI AM62x | dfu-util | USB DFU (tiboot3→tispl→u-boot) | https://sourceforge.net/p/dfu-util | `ti-am62x`（进程插件，脚手架） |
| CIX CD8180 | dd | 存储写盘（BIOS/OS） | — | `cix`（命令插件，脚手架） |
| D-Robotics RDK X3/X5 | fastboot | Fastboot (hobot-miniboot) | https://github.com/nmeum/android-tools | `rdk`（进程插件，脚手架） |
| OPI RV2 (SpacemiT K1) | fastboot | Fastboot | https://github.com/nmeum/android-tools | `opirv2`（进程插件，脚手架） |
| 算能 Sophgo / CVITEK | usb_dl | USB download | https://doc.sophgo.com | `sophgo`（命令插件，脚手架） |
| Unisoc | spd_dump | FDL | https://github.com/ilyakurdyukov/spreadtrum_flash | 用 `generic-command` 包装 |
| Samsung | Heimdall | Download | https://github.com/Benjamin-Dobell/Heimdall | `samsung-heimdall`（命令插件） |
| 多平台 | snagboot | DFU/SDP/BootROM | https://github.com/bootlin/snagboot | 用 `generic-command` 包装 |
| 通用 | fastboot | Fastboot | https://github.com/nmeum/android-tools | `generic-fastboot`（命令插件） |
| 通用 | dfu-util | USB DFU | https://sourceforge.net/p/dfu-util | `generic-dfu`（命令插件） |
| 通用 | bmaptool | 块设备 | https://github.com/yoctoproject/bmaptool | `generic-bmaptool`（命令插件） |
| 通用 | flashrom | SPI/LPC | https://github.com/flashrom/flashrom | `generic-flashrom`（命令插件） |
| 通用 | 任意 CLI | — | — | `generic-command`（进程插件，free-form args） |

### 支持路线图

- **当前重点（先真机验收）**：MTK · 高通 Qualcomm · Rockchip · 全志 Allwinner · 树莓派 Raspberry Pi · NVIDIA Jetson · TI AM62x —— 平台软件已就绪，待真机刷写验证。
- **后续加入**：CIX（✅脚手架）· 地瓜(D-Robotics)（✅脚手架）· OPI RV2（✅脚手架）· K230 · STM · fastboot 专用流。
- **暂不优先（均已有命令插件，资源二进制待补）**：紫光(Unisoc) · 龙芯(Loongson) · 晶晨(Amlogic，✅资源) · NXP · 算能(Sophgo) · 小米 · 三星(Samsung) · 麒麟 · 昇腾 · 海思 · 匠芯创(ArtInChip) · C905。

已用**真实 CLI** 核对命令模板：rkdeveloptool（源码构建）、fastboot、dfu-util、sunxi-fel、bmaptool、flashrom、heimdall、uuu、rpiboot、xfel、qdl、mtkclient、edl、pyamlboot、snagboot、spd_dump、tegrarcm（见 [docs/REAL_TOOLS.md](docs/REAL_TOOLS.md)）。已用自包含 `win-x64` 验证 Windows 编译。无设备时这些工具会报“未找到设备”；**真机刷写仍需硬件验收**。

### 平台

- 内置写盘路径 Linux/Windows 均已实现（`/dev/sdX` vs `\\.\PhysicalDriveN`）。
- 插件可声明 `platforms`（`linux`/`windows`/`macos`），不匹配自动跳过；`--cli providers` 显示如 `[linux]`。
- Linux-first 工具（bmaptool、flashrom、xfel、sunxi-fel、qdl 等）在 Windows 需自备工具或 WSL；Python 插件在 Windows 需 Python（解释器自动 `python3→python` 回退）。

## x86 怎么烧录

x86 没有 maskrom/BROM，不需要厂商烧录协议。按用途分：

1. **U 盘 / 硬盘（启动盘或系统盘）**：用内置 `Write SD / USB`（`sdcard`），把 `.img/.img.xz/.img.gz/.zip` 或 **hybrid `.iso`** 原始写入目标盘。Linux 选 `/dev/sdX`，Windows 选 `\\.\PhysicalDriveN`。
2. **装到本机磁盘**：同上，选目标磁盘；务必确认设备号，别写到系统盘。
3. **BIOS/SPI 固件**：用 `generic-flashrom`（Linux，`flashrom -p internal -w <fw>`）。
4. **虚拟机 / 仿真**：同一镜像直接给 QEMU，或用 `qemu-img` 转换。

> 非 hybrid 的 ISO 直接写 U 盘可能无法 UEFI 启动，需 isohybrid/Rufus 等先处理。x86 镜像也走内置写盘，不需要额外插件。

## 目录结构

```
RoboOSImager.csproj       项目（net10.0，Avalonia）
Program.cs                GUI / CLI 入口（--cli 走 CLI）
App.axaml(.cs)            Avalonia 应用
MainWindow.axaml(.cs)     主窗口：按 provider 动态建页签/表单
Cli.cs                    CLI 参数解析
Providers/                IFlashProvider 抽象 + 内置 rockchip / sdcard
Plugins/                  插件发现 + 进程/命令插件适配
Services/
  RkFlashService.cs       调用 rkdeveloptool（ld/db/cs/wl/ef/rd）
  DiskImageWriter.cs      写盘分派（Linux / Windows）
  WindowsRawDisk.cs       Windows 物理盘写入（锁卷/卸载/扇区对齐）
  ImageStreams.cs         .xz/.gz/.zip 解压
  Paths.cs                查找 miniloader / rkdeveloptool
examples/plugins/<id>/    示例插件（默认不加载）
tests/RoboOSImager.Tests/ xUnit 测试
Assets/MiniLoaderAll.bin  内置 miniloader
99-rk-rockusb.rules       Rockusb udev 规则
app.manifest              Windows UAC（requireAdministrator）
docs/                     插件指南、架构、发布说明
.github/workflows/        CI（build+test）与 Release（tag 触发）
```

## 环境要求

- **.NET SDK 10**。
- **Rockchip**：`rkdeveloptool`（GPL-2.0，独立进程调用）。可放 `PATH`，或用 `RKDEVELOPTOOL` / `--rkdeveloptool` 指定；Windows 用 `rkdeveloptool.exe`（放程序同目录或 `tools/`）。
- **Linux**：写 `/dev/sdX` 需 root；把 `99-rk-rockusb.rules` 放到 `/etc/udev/rules.d/` 可放宽 maskrom 设备权限。
- **Windows**：写 `\\.\PhysicalDriveN` 需管理员（manifest 已要求 UAC）；maskrom 需先装 Rockchip USB 驱动（`tools/windows/Rockchip_DriverAssitant_*.zip`）。厂商工具放 `tools\windows\` 即可被找到；清单/检查见 [docs/WINDOWS_TOOLS.md](docs/WINDOWS_TOOLS.md)。

## 构建 / 运行 / 发布

```bash
dotnet run                                    # GUI
dotnet run -- --cli --help                    # CLI

dotnet publish -c Release -r linux-x64 --self-contained true
dotnet publish -c Release -r win-x64   --self-contained true
```

Windows 上手（构建、放工具、检查）：见 [docs/WINDOWS_TOOLS.md](docs/WINDOWS_TOOLS.md) 的“快速开始”。

## CLI

```
--cli ld                                         # 列出 Rockchip 设备（maskrom）
--cli rkflash --image <raw.img> [--storage emmc|sd] [--loader <bin>] [--rkdeveloptool <path>]
--cli erase-qspi [--loader <bin>] --yes [--rkdeveloptool <path>]
--cli write --image <img[.xz|.gz|.zip]> --device <path> [--verify]
--cli version                                    # 版本
--cli providers                                  # 列出某厂商的 SoC 型号 / modes / 表单
--cli socs                                       # 列出所有厂商的 SoC 型号目录
--cli run --provider <id> --mode <mode> [--image <path>] [--opt key=value ...]
```

- `rkflash` 镜像必须是**原始 `.img`**；默认用内置 `MiniLoaderAll.bin`。
- `erase-qspi` 会清空 SPI NOR，必须加 `--yes`。
- `write` 的 `--device`：Linux `/dev/sdX`，Windows `\\.\PhysicalDrive2`。
- `run` 可调用任意 provider/mode（含插件），`--opt` 可重复；`--opt soc=<型号>` 选 SoC（如 `--opt soc=rk3588`），`--opt device=<port>` 是实际端口/块设备。

## Rockchip 流程

```
rkdeveloptool ld            # 等 maskrom（VID 0x2207）
rkdeveloptool db <loader>   # 刷内置 miniloader
rkdeveloptool cs 1|2        # 选 eMMC / SD（可选）
rkdeveloptool wl 0 <image>  # 原始字节写镜像
rkdeveloptool rd            # 复位
```

清 QSPI：`ld → db <loader> → cs 9 → ef → rd`。

## 写 SD / USB

- Linux：`FileStream` 写 `/dev/sdX`，`Flush(true)` 落盘。
- Windows：打开 `\\.\PhysicalDriveN`，锁/卸载该盘卷，按扇区对齐写，`FlushFileBuffers`，回读校验。

## 插件

烧录后端统一为 `IFlashProvider`。内置 `rockchip`、`sdcard`；外部插件放 `$ROBOOSIMAGER_PLUGINS`（默认 `<程序目录>/plugins/`），每个子目录一个 `manifest.json`。

- `kind: "process"`：`exec`（可配 `interpreter`）按 JSON 行协议通勤，语言无关。
- `kind: "command"`：manifest 的 `commands`（`mode → 步骤 → argv`）由主程序执行，占位符 `{字段}` / `{image}` / `{assets}` / `{pluginDir}`，适合包装现成 CLI。
- 同 `id` 的插件**替换**内置 provider；`forms` 决定 GUI 表单。

完整 manifest 字段、协议、示例与新增厂商步骤见 **[docs/PLUGINS.md](docs/PLUGINS.md)**。

## 版本与发布

- 应用版本：`RoboOSImager.csproj` 的 `<Version>`，语义化 `MAJOR.MINOR.PATCH`；`--version` / `--cli version` 查看。
- tag：`vX.Y.Z` 与 `<Version>` 一致，推送后由 `.github/workflows/release.yml` 构建 **linux-x64 + win-x64** 自包含包并创建 GitHub Release。
- CI：`.github/workflows/ci.yml` 在 ubuntu/windows 上 build + test。
- 插件版本：manifest 的 `version`（插件自身）+ `apiVersion`（主机契约，当前 `1`）；`--cli providers` 显示插件版本。

详见 [docs/RELEASING.md](docs/RELEASING.md)。

厂商工具可一键构建/核对：`tools/build-tools.sh --check` / `tools/build-tools.sh`（版本锁定在 `tools/tools.lock.json`，见 [docs/REAL_TOOLS.md](docs/REAL_TOOLS.md)）。

## 测试

```bash
dotnet test tests/RoboOSImager.Tests
```

覆盖：表单解析、插件发现（坏 manifest / 版本跳过）、命令插件占位符替换与执行、`.img.gz` 写盘 + 回读校验。

## 已知限制

- **Windows 裸盘写入未在真机验证**，需在 Windows + 测试盘验收。
- `.zst/.zstd` 暂不支持，需先解压。
- Rockchip Windows `rkdeveloptool.exe` 与 USB 驱动未随包分发（驱动在 `tools/`，未提交）。
- 尚无 deb / AppImage / MSIX / Inno Setup 打包。
- 除 Rockchip 外，各厂商命令模板/插件未真机验证。

## 许可证

- 本工程代码按项目约定发布。
- `rkdeveloptool` 为 **GPL-2.0**，仅作为独立可执行文件被调用（独立进程，不构成链接）。分发二进制时需遵守 GPL（提供源码/声明）。
