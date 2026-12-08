# 烧录指南：SoC → 目标设备（版型）→ 一键烧录

本文按「**选 SoC → 选目标设备（版型）→ 选 `.img` → Run**」的流程，列出每个平台的工具、引导链和 BL 资源。插件内部的分区 / loader / 地址 / FDL 等细节由 `deviceDefaults` 按版型自动填充，正常流程只需要 **SoC + 版型 + 镜像**。

> 统一标准见 [PLUGIN_STANDARD.md](PLUGIN_STANDARD.md)；工具来源见 [REAL_TOOLS.md](REAL_TOOLS.md) / [WINDOWS_TOOLS.md](WINDOWS_TOOLS.md)。

---

## 1. 两级选择

| 层级 | 含义 | manifest 字段 | 例 |
|---|---|---|---|
| **SoC** | 芯片/平台 | `soc` / `socName` | `rk3588` / `Rockchip RK3588` |
| **目标设备** | 具体板型 | `boards[].id` / `name` | `orangepi5plus` / `Orange Pi 5 Plus` |

- 一个插件可以跨多颗 SoC（`mtk-genio` 的 MT8390/MT8395、`nvidia-tegra` 的 T234/T194、`qcom-edl` 的 QCS6490/QCM6490/QCS8550）；切换 SoC 后「目标设备」下拉只显示该 SoC 的版型。
- 切换版型会自动重套该版型的 `deviceDefaults`（loader / partition / package / fdl / 地址等），无需手填。

### GUI

```
烧录方式：连着板卡烧录
SoC / 平台：Rockchip RK3588 · Rockchip (...)
目标设备：Orange Pi 5 Plus [orangepi5plus] · Rockchip RK3588
已连接设备：扫描设备（可选，自动填入端口/块设备）
镜像：/path/to/armbian.img
Run
```

### CLI

```bash
# 列出 SoC / 版型 / 工具
robo-os-imager --cli providers

# 板卡烧录（process / command 插件通用）
robo-os-imager --cli run --provider rockchip --mode flash \
    --image armbian.img \
    --opt board=orangepi5plus

# 需要端口的插件（串口/块设备）
robo-os-imager --cli run --provider mtk --mode write \
    --image boot.img --opt board=x8390 --opt device=/dev/ttyUSB0

# 写 SD/USB 块设备
robo-os-imager --cli run --provider raspberry-rpiboot --mode flash \
    --image armbian.img --opt board=cm5 --opt device=/dev/sdX
```

`--opt board=<id>` 选择版型；`--opt device=<port>` 是实际端口/块设备（可选，扫描后自动填）。当插件把 `device` 建成版型下拉时，`device` 就等于 `board`。

---

## 2. SoC / 目标设备矩阵

| SoC | 目标设备（版型） | 插件 | 工具（Windows） | 引导 / BL |
|---|---|---|---|---|
| **MT8390 (Genio 700)** | X8390 EVK | `mtk-genio` | 原生 `mtk-flash` | `boot/x8390/lk.bin` |
| **MT8395 (Genio 1200)** | Radxa NIO 12L | `mtk-genio` | 原生 `mtk-flash` | `boot/radxa-nio-12l/lk.bin` |
| **MT8390** | 任意（写分区） | `mtk` | 原生 `mtk-flash` | `boot/x8390/lk.bin` |
| **QCS6490** | Thundercomm Rubik Pi 3 | `qcom` | 原生 `qdl` | `boot/`（firehose + nhlos，48 个） |
| **QCS6490 / QCM6490 / QCS8550** | 同名 SoC | `qcom-edl` | 原生 `qdl` / `edl` | `boot/prog_firehose_*.elf` |
| **RK3588** | Orange Pi 5 Plus · Radxa Rock 5B · Khadas Edge 2 | `rockchip` | 原生 `rkdeveloptool` | `boot/MiniLoaderAll.bin` |
| **Allwinner A733 (sun60iw2)** | A733 EVB | `allwinner-sunxi-fel` / `allwinner-xfel` | 原生 `sunxi-fel` / `xfel` | `boot/emmc-thunk.bin` |
| **BCM2712** | CM5 · CM4 · Pi 5 · Pi 4 | `raspberry-rpiboot` | 原生 `rpiboot` | mass-storage-gadget（rpiboot 内置） |
| **Tegra234 (Orin)** | Orin Nano / Orin NX / AGX Orin Devkit | `nvidia-tegra` | 原生 `tegrarcm` / `tegrarcm_v2` | `boot/jetson-orin-nx/`（BOOTAA64.efi + uefi_jetson.bin） |
| **Tegra194 (Xavier)** | Xavier NX Devkit | `nvidia-tegra` | 原生 `tegrarcm` | 同上（按 L4T 包） |
| **TI AM62x** | BeaglePlay · SK-AM62 · AM62x EVM | `ti-am62x` | 原生 `dfu-util` | `boot/am62x/{tiboot3,tispl,u-boot}.bin` |
| **CIX P1 (CD8180)** | Orange Pi 6 Plus · Radxa Orion O6 | `cix` | 内置写盘 | `boot/opi6plus/`（FlashUpdate.efi + BOOTX64.EFI） |
| **D-Robotics X5** | RDK X5 | `rdk` | 原生 `fastboot` | `boot/rdk_x5/`（miniboot 2GB/4GB） |
| **SpacemiT K1** | Orange Pi RV2 | `opirv2` | 原生 `fastboot` | `boot/rv2/`（FSBL + u-boot-opensbi + bootinfo） |
| **Sophgo CV1800B** | Milk-V Duo | `sophgo` | 厂商 `usb_dl` | `boot/duo/`（fip.bin + boot.sd） |
| **Amlogic S905/S912/S922X/S905X3…** | Khadas VIM/VIM2/VIM3、ODROID-C4/N2、Libre Computer、P212/P241/Q200/S400/SEI510/SEI610/U200（17 版） | `amlogic-pyamlboot` | 原生 `boot-g12` | `boot/<board>/u-boot.bin*` |
| **Unisoc T117** | T117 | `unisoc-spd-dump` | 原生 `spd_dump` | `boot/{nor,t117}_fdl1.bin` |
| **NXP i.MX 8M/8QM/93/95** | i.MX 8M Plus/Mini、8QuadMax、93、95 | `nxp-uuu` | 原生 `uuu` | 🟡 板级 BSP（`boot/README.md`） |
| **Samsung Exynos** | Exynos 设备 | `samsung-heimdall` | 社区 `heimdall` | 🟡 官方固件 |
| **Snapdragon** | 小米设备 | `xiaomi` | 原生 `fastboot` | 🟡 设备固件 |
| **HiSilicon Kirin** | Kirin 设备 | `kirin` | 原生 `fastboot` | 🟡 设备固件 |
| **HiSilicon Hi37xx** | Hi37xx 设备 | `hisilicon` | 原生 `fastboot` | 🟡 设备固件 |
| **Amlogic C905** | C905 STB | `c905` | 原生 `fastboot` | 🟡 设备固件 |
| **ArtInChip** | ArtInChip EVB | `artinchip` | 厂商 `aicupg` | 🟡 SDK build |
| **Loongson 2K/3A** | Loongson 板 | `loongson` | 内置写盘 | —（img 直写） |
| **Ascend** | Ascend 板 | `ascend` | 内置写盘 | —（img 直写） |
| **Generic** | DFU / fastboot / flashrom / bmaptool / snagboot / free-form | `generic-*` | 原生 / 厂商 | — |

---

## 3. 各平台烧录流程

### MTK（BROM → DA → fastboot）
1. 板子进 BROM/Preloader（按住下载键上电）。
2. `mtk-flash` 下发 `boot/<board>/lk.bin`（DA）。
3. 进入 fastboot 后写 `boot`（或指定分区）/ 系统镜像。

### 高通（EDL 9008 → Firehose）
1. 板子进 EDL（9008）。
2. `qdl` 加载 `boot/prog_firehose_ddr.elf`，按 `rawprogram*.xml` + `patch*.xml` 写 UFS/eMMC。
3. Rubik Pi 3 的完整 FlatBuild 在 `qcom/boot/`。

### Rockchip（Maskrom）
1. 板子进 Maskrom（按住 RECOVERY 上电）。
2. `rkdeveloptool db boot/MiniLoaderAll.bin` → `wl`/`ul` 写 eMMC/SD。

### 全志（FEL）
1. 板子进 FEL（按住 FEL 上电）。
2. `sunxi-fel` / `xfel` 下载 `emmc-thunk.bin`，再写 eMMC / SPI。

### 树莓派 CM（rpiboot）
1. CM 拨到 USB Boot，插 USB。
2. `rpiboot` 把 eMMC 暴露成块设备（mass-storage-gadget）。
3. 自动识别块设备并写 `.img`（也可 `expose` 后手动写）。

### 英伟达 Jetson（RCM / tegraflash）
1. 板子进 RCM（按住 RECOVERY 上电）。
2. `tegrarcm` / `tegrarcm_v2` 下发 BCT + bootloader，随后 `flash.sh` 写 eMMC/NVMe。
3. Orin（T234）的原生 RCM 帧需真机校准；材料在 `boot/jetson-orin-nx/`。

### TI AM62x（DFU）
1. 板子进 DFU（BOOT 拨到 USB/DFU）。
2. `dfu-util` 依次下发 `tiboot3.bin` → `tispl.bin` → `u-boot.img`，再写 eMMC/SD。

### CIX / RDK / OPi RV2 / SOPHGO（fastboot / 厂商工具）
- CIX：内置写盘把 BIOS/OS `.img` 写到 SD/NVMe；EFI 更新包在 `boot/opi6plus/`。
- RDK X5：`fastboot` 写 `boot/rdk_x5/` 的 miniboot + system。
- OPi RV2（K1）：`fastboot stage FSBL.bin` → `u-boot-opensbi.itb` → 写 GPT/bootinfo/env/rootfs。
- SOPHGO Duo：`usb_dl -c cv181x -i boot/duo`。

### 晶晨（pyamlboot）
1. 板子进 USB Burn 模式。
2. `boot-g12` 下发 `boot/<board>/u-boot.bin*`，进入 U-Boot 后写 eMMC/SD。

### 紫光（spd_dump）
1. 板子进 SPD 下载模式。
2. `spd_dump exec fdl boot/t117_fdl1.bin ...` 后写分区。

---

## 4. 默认值机制（为什么只要版型 + 镜像）

每个版型在 `deviceDefaults` 里带一组内部默认值，键是版型 id（`"*"` 兜底）：

```json
"deviceDefaults": {
  "*":      { "storage": "emmc", "loader": "boot/MiniLoaderAll.bin" },
  "rock5b": { "storage": "sd" }
}
```

应用顺序（**用户显式值永远优先**）：

```
用户参数 → deviceDefaults[board] → deviceDefaults["*"] → 表单字段 default
```

- `board` 参数缺省时回退到 `device`，所以命令插件（`device` = 版型）和 process 插件（`device` = 端口）都能命中。
- 结果由 `PluginManifest.ApplyDefaults()` 统一合并，`CommandFlashProvider` / `ProcessFlashProvider` 共用。

---

## 5. 资源缺口（需要板级固件）

以下 7 组命令/工具已就绪，但 BL 需要厂商 BSP 或设备固件，`boot/README.md` 已标注需求：

| 插件 | 需要的资源 |
|---|---|
| `nxp-uuu` | `imx-boot` / `zImage` / `dtb`（按板型，公开只有 Variscite 旧镜像） |
| `samsung-heimdall` | `sboot.bin` / PIT（Odin 固件） |
| `xiaomi` | 设备 `boot.img` / `vbmeta` 等（MIUI/HyperOS 固件） |
| `kirin` | 设备 fastboot 固件 |
| `hisilicon` | 设备 fastboot 固件 |
| `artinchip` | SDK 构建的 U-Boot/SPL |
| `c905` | 设备固件 |
| `unisoc-spd-dump` | FDL2（`boot/nor_fdl2.bin`，来自具体设备固件；FDL1 已自带） |

给到固件后放进 `boot/<board>/`，并在 `boot/README.md` 记录来源即可，无需改代码。

---

## 6. 排障

| 现象 | 检查 |
|---|---|
| 扫描不到设备 | 是否进下载模式（BROM/EDL/Maskrom/FEL/RCM/DFU/USB Burn）；驱动（WinUSB/libusb）是否装好 |
| `{token} is not set` | 版型没选或 `deviceDefaults` 缺该字段；用 `--opt key=value` 显式补 |
| 找不到工具 | `tools/windows/<tool>.exe` 是否存在；或加入 `PATH` |
| 写入后不启动 | 确认 BL 与版型匹配（`boot/<board>/`）；检查 GPT/分区表 |
| 权限不足（Windows） | 以管理员运行（写 `\\.\PhysicalDriveN` 需要 UAC） |
