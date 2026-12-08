# 烧录指南：厂商 → SoC 型号 → 一键烧录

本文按「**选厂商 → 选 SoC 型号 → 选 `.img` → Run**」的流程。烧录协议和 BootLoader 都是 **SoC 级**的，所以主流程只选 SoC；板型（Orange Pi 5 Plus 等）只在内部用于匹配分区/默认值，不出现在界面上。

> 统一标准见 [PLUGIN_STANDARD.md](PLUGIN_STANDARD.md)；工具来源见 [REAL_TOOLS.md](REAL_TOOLS.md) / [WINDOWS_TOOLS.md](WINDOWS_TOOLS.md)。

---

## 1. 选择流程

| 层级 | 含义 | manifest 字段 | 例 |
|---|---|---|---|
| **厂商 / 平台** | 烧录工具 | 插件 id | `rockchip` · `mtk-genio` · `qcom-edl` |
| **目标设备** | **SoC 型号** | `socs[]` | `rk3588` · `mt8390` · `qcs6490` |

- 「目标设备」下拉 = **该厂商全部 SoC 型号**，带筛选框（输入 `3588` / `orin` / `genio` 即可过滤）。
- 没有内置 BL 的型号显示 `· 需 BL`，仍可选，但需要把 BootLoader 放进 `boot/`。
- 板型自动匹配：内部按 SoC 选一个版型来取 `deviceDefaults` 和 `boot/<board>/`，用户无需选择；需要覆盖时用 `--opt board=<id>`。

### GUI

```
烧录方式：连着板卡烧录
厂商 / 平台：Rockchip (maskrom, process plugin)
目标设备（SoC 型号）：[筛选框] RK3588
已连接设备：扫描设备（可选，自动填入端口/块设备）
镜像：/path/to/armbian.img
Run
```

### CLI

```bash
# 查看所有厂商的 SoC 型号目录
robo-os-imager --cli socs

# 直接按 SoC 烧录
robo-os-imager --cli run --provider rockchip --mode flash \
    --image armbian.img --opt soc=rk3588

# 需要端口的插件（串口/块设备）
robo-os-imager --cli run --provider mtk --mode write \
    --image boot.img --opt soc=mt8390 --opt device=/dev/ttyUSB0

# 写 SD/USB
robo-os-imager --cli run --provider raspberry-rpiboot --mode flash \
    --image armbian.img --opt soc=bcm2712 --opt device=/dev/sdX
```

`--opt soc=<id>` 选 SoC；`--opt board=<id>` 是可选的内部覆盖；`--opt device=<port>` 是实际端口/块设备。

---

## 2. SoC 覆盖

当前共 **650+ 条 SoC 型号（按工具去重后 460+ 个）**，按厂商/工具分组：

| 厂商 / 插件 | SoC 数 | 代表型号 | 已内置 BL（`bl=true`） |
|---|---:|---|---|
| Rockchip `rockchip` | 31 | RK3588 · RK3588S · RK3568 · RK3399 · RK3328 · RV1126 · PX30 | RK3588 · RK3588S |
| MediaTek `mtk` / `mtk-genio` | 62 | MT8390 · MT8395 · MT8195 · MT8183 · MT6765 · MT6893 | MT8390 · MT8395 |
| Qualcomm `qcom` / `qcom-edl` | 87 | QCS6490 · QCM6490 · QCS8550 · SM8550 · SM8650 · SDM845 | QCS6490 · QCM6490 |
| Allwinner `allwinner-*` | 38 | A733 · A523 · A527 · H616 · H618 · H700 · T527 · D1 | A523 · A733 |
| Amlogic `amlogic-pyamlboot` | 28 | S905X · S905X3 · S912 · S922X · A311D · T972 · C308L | S905X · S905X2 · S905X3 · S905D · S905D3 · S912 · S922X · A311D · S805X |
| Amlogic STB `c905` | 3 | C905 · C908 · C908X | — |
| NVIDIA `nvidia-tegra` | 7 | T234 (Orin) · T194 (Xavier) · T186 · T124 · T20 | T234 · T194 |
| TI `ti-am62x` | 32 | AM6254 · AM6232 · AM62A7 · AM6442 · AM3358 · AM5728 | AM62x 全系 |
| NXP `nxp-uuu` | 20 | i.MX 8M Plus · i.MX 8M Mini · i.MX 8QuadMax · i.MX 93 · i.MX 95 | —（板级 BSP） |
| SOPHGO `sophgo` | 10 | CV1800B · CV1812H · SG2002 · SG2042 | CV18xx |
| CIX `cix` | 2 | CD8180 (P1) · CD8160 (P1S) | CD8180 |
| D-Robotics `rdk` | 3 | X5 · X3 · S100 | X5 |
| SpacemiT `opirv2` | 2 | K1 · K1 Pro | K1 |
| ArtInChip `artinchip` | 6 | D211 · D213 · D223 · D133 · G102 | —（SDK build） |
| Unisoc `unisoc-spd-dump` | 21 | T117 · T606 · T610 · T616 · T618 · T760 · SC9863A | T117 |
| HiSilicon `hisilicon` | 19 | Hi3798 · Hi3798M · Hi3519 · Hi3559 | —（设备固件） |
| HiSilicon `kirin` | 21 | Kirin 990 · 9000 · 9000S · 970 · 960 | —（设备固件） |
| Samsung `samsung-heimdall` | 36 | Exynos 990 · 9820 · 9810 · 8895 · 2200 · 2400 | —（官方固件） |
| Snapdragon `xiaomi` | 13 | SM8550 · SM8650 · SDM845 · MT6983 | —（设备固件） |
| Loongson `loongson` | 7 | 2K1000 · 3A5000 · 3A6000 | 直写（无需 BL） |
| Ascend `ascend` | 6 | 310 · 310P · 610 · 910B | 直写（无需 BL） |
| Broadcom `raspberry-rpiboot` | 6 | BCM2712 (Pi5/CM5) · BCM2711 (Pi4/CM4) · BCM2837 | rpiboot 内置 |
| Generic `generic-*` | 1 | 任意 | — |

> 型号清单是**可扩展数据**：在插件 manifest 的 `socs` 数组里加一行即可，不需要改代码。

---

## 3. 各平台烧录流程

### Rockchip（Maskrom → rkdeveloptool）
1. 板子进 Maskrom（按住 RECOVERY 上电）。
2. 选 SoC（如 `rk3588`）→ `rkdeveloptool db boot/MiniLoaderAll.bin` → 写 eMMC/SD。

### MediaTek（BROM → DA → fastboot）
1. 板子进 BROM/Preloader。
2. `mtk-flash` 下发对应 SoC 的 `lk.bin`（MT8390 → `boot/x8390/`，MT8395 → `boot/radxa-nio-12l/`）。
3. 进入 fastboot 后写分区/系统镜像。

### Qualcomm（EDL 9008 → Firehose）
1. 板子进 EDL。
2. `qdl` 加载 `prog_firehose_*.elf`，按 `rawprogram*.xml` + `patch*.xml` 写 UFS/eMMC。

### 全志（FEL）
1. 板子进 FEL。
2. `sunxi-fel` / `xfel` 下发 `emmc-thunk.bin`（sun60iw2：A523/A733），再写 eMMC/SPI。

### Amlogic（pyamlboot）
1. 板子进 USB Burn 模式。
2. `boot-g12` 下发对应板型的 `u-boot.bin*`，进入 U-Boot 后写 eMMC/SD。

### NVIDIA Jetson（RCM / tegraflash）
1. 板子进 RCM。
2. `tegrarcm` / `tegrarcm_v2` 下发 BCT + bootloader，随后 `flash.sh` 写 eMMC/NVMe。

### TI AM62x（DFU）
1. 板子进 DFU。
2. `dfu-util` 下发 `tiboot3.bin` → `tispl.bin` → `u-boot.img`，再写 eMMC/SD。

### 树莓派 CM（rpiboot）
1. CM 拨到 USB Boot，插 USB。
2. `rpiboot` 暴露 eMMC 为块设备，自动识别并写 `.img`。

### CIX / RDK / OPi RV2 / SOPHGO
- CIX：内置写盘写 SD/NVMe；EFI 更新包在 `boot/opi6plus/`。
- RDK X5：`fastboot` 写 miniboot + system。
- OPi RV2（K1）：`fastboot stage FSBL.bin` → `u-boot-opensbi.itb` → 写 GPT/bootinfo/env/rootfs。
- SOPHGO Duo：`usb_dl -c cv181x -i boot/duo`。

### 紫光（spd_dump）
1. 板子进 SPD 下载模式。
2. `spd_dump exec fdl boot/t117_fdl1.bin ...` 后写分区。

---

## 4. 默认值机制

`deviceDefaults` 的键可以是 **SoC id**（主）或 **板型 id**（可选覆盖），`"*"` 兜底：

```json
"deviceDefaults": {
  "*":      { "storage": "emmc" },
  "rk3588": { "loader": "boot/MiniLoaderAll.bin" },
  "rk3588s": { "loader": "boot/MiniLoaderAll.bin" }
}
```

应用顺序（**用户显式值永远优先**）：

```
用户参数 → deviceDefaults[board] → deviceDefaults[soc] → deviceDefaults["*"] → 表单 default
```

- 主流程传 `soc`；内部自动选一个匹配的 `board`（用于 `boot/<board>/` 和板级覆盖）。
- `--opt board=<id>` 可显式覆盖。

---

## 5. 资源缺口（需要板级固件）

SoC 目录已列全，但以下厂商还没有可公开分发的 BL；UI 会显示 `· 需 BL`：

| 插件 | 需要的资源 |
|---|---|
| `nxp-uuu` | `imx-boot` / `zImage` / `dtb`（按板型） |
| `samsung-heimdall` | `sboot.bin` / PIT（Odin 固件） |
| `xiaomi` | 设备 `boot.img` / `vbmeta` 等 |
| `kirin` / `hisilicon` | 设备 fastboot 固件 |
| `artinchip` | SDK 构建的 U-Boot/SPL |
| `c905` | 设备固件 |
| `unisoc-spd-dump` | FDL2（FDL1 已自带） |

给到固件后放进 `boot/<soc>/` 或 `boot/<board>/`，并在 `boot/README.md` 记录来源即可，无需改代码。

---

## 6. 排障

| 现象 | 检查 |
|---|---|
| 下拉里找不到型号 | 用筛选框搜 id（如 `3588`）；或在 manifest `socs` 里补一行 |
| 显示 `· 需 BL` | 该 SoC 没有内置 BootLoader，需放入 `boot/` |
| 扫描不到设备 | 是否进下载模式（BROM/EDL/Maskrom/FEL/RCM/DFU/USB Burn）；驱动是否装好 |
| `{token} is not set` | 该 SoC 的 `deviceDefaults` 缺字段；用 `--opt key=value` 显式补 |
| 找不到工具 | `tools/windows/<tool>.exe` 是否存在；或加入 `PATH` |
| 写入后不启动 | BL 是否与 SoC 匹配；检查 GPT/分区表 |
| 权限不足（Windows） | 以管理员运行（写 `\\.\PhysicalDriveN` 需要 UAC） |
