# 插件统一标准（命令插件 / 资源插件）

Robo-OS Imager 的所有厂商后端遵循**同一套标准**：**命令插件（工具）** + **资源插件（BL 二进制）**，两件套缺一不可。目标是：**选好设备 + Armbian `.img`，一键烧录**，CLI 优先，Windows / Linux 原生。

---

## 1. 一句话模型

```
命令插件 = 工具(原生 CLI) + 设备选择(device) + 镜像(image)
资源插件 = 该 device 对应的 BootLoader 二进制(boot/<device>/*.bin)，作为 device 的附属
```

烧录流程：

```
选 device  ──►  资源插件给出该 device 的 BL bins
            ──►  命令插件调用原生工具，把 armbian .img 写进该 device
```

---

## 2. 命令插件标准

### 2.1 必备形态

| 项 | 要求 |
|---|---|
| `kind` | `process`（有逻辑/多步，如 mtk-fastboot、qdl-firehose）或 `command`（简单包裹现成 CLI） |
| `class` | `board`（连着板卡烧录）或 `storage`（连着存储烧录，写 SD/U 盘/eMMC 块设备） |
| `modes` | 至少 `flash`；可选 `detect`（列设备）、`erase` |
| `platforms` | 至少 `["linux","windows"]` |

### 2.2 表单字段（form fields）—— 标准契约

`flash` 模式**必须**包含：

| 字段 | 含义 | 必填 |
|---|---|---|
| `device` | 目标设备：板子型号 / SoC / 串口 / USB / 块设备（`/dev/sdX`、`\\.\PhysicalDriveN`） | ✅ |
| `image` | Armbian / robo-os 镜像 `.img`（`.img` / `.img.xz` / `.img.gz` / `.img.zip`） | ✅ |

可选/高级字段（**不应成为标准流程的阻塞项**，由设备 profile 自动决定）：
`port`、`storage`、`verify`、工具路径（`qdl`/`rkdeveloptool`/…）。

> 原则：**标准流程只暴露 `device` + `image`**；`partition` / `address` / `loader` / `fdl` 这类属于「设备 profile 的内部细节」，能自动解析就自动解析，不要逼用户填。

### 2.3 工具要求

- **原生 CLI 优先**：Windows 用 `tools/windows/<tool>/<tool>.exe`，Linux 用 `tools/linux/<tool>`（或 PATH）。
- 工具不是原生的 → **打 patch 编译成原生**（`patches/<tool>-windows.patch`），随仓库构建（`tools/windows/build/build-msvc.bat`）。
- 实在无法原生（如闭源 GUI 工具）→ 退化为「官方 Windows 版 exe 直接 vendor」或「WSL 包装」，并在 `boot/README.md` 注明。
- **只在乎 CLI**：GUI 不是硬性要求，manifest 的 command/process 走 CLI。

### 2.4 设备 profile（device → 资源 + 步骤）

`device` 的取值决定两件事：
1. 去 `boot/<device>/` 取该设备的 BL bins；
2. 用该设备的烧录步骤（process 插件里的 flasher.py 分支，或 command 插件的命令模板）。

例：
```
device = x8390     → boot/x8390/lk.bin      → mtk-flash BROM→DA→fastboot
device = qcs6490   → boot/qcs6490/firehose  → qdl firehose
device = a733      → boot/a733/emmc-thunk.bin → sunxi-fel FEL→eMMC
```

---

## 3. 资源插件标准

### 3.1 定位

资源插件是**命令插件 `device` 参数的附属**：为某个设备提供 BootLoader / 引导二进制。

### 3.2 结构与命名

```
examples/plugins/<command-plugin>/
  manifest.json
  flasher.py            (process 时)
  boot/
    <device>/           ← 目录名 = 命令插件的 device 取值
      <role>.bin        ← 纯二进制，按角色命名
      README.md         ← 每个 bin 的用途 + 来源(fork 地址)
```

### 3.3 内容规则

- **尽量都是 `.bin`**（BootLoader / DA / FDL / miniloader / u-boot / firehose 等）。固件可用 `.img`/`.elf`，但优先 `.bin`。
- 命名按角色：`lk.bin`、`miniloader.bin`、`firehose.bin`、`fdl1.bin`、`u-boot.bin`、`bl2.bin`、`uefi_jetson.bin` …
- **每个 bin 在 `boot/README.md` 写清**：用途、来源仓库（优先 `wentywenty/*` fork）、版本/校验。
- 二进制优先来自 **wentywenty 名下的 fork**（`boot-assets`/`rkbin`/`usbboot`/`edk-nvbin`/`hobot-miniboot`/`pyamlboot`/`mfgtools`/`bios`/`buildroot`…），避免上游变动。

### 3.4 资源缺口

若某设备暂时没有 BL 二进制：
- `boot/<device>/README.md` 明确写「需要：`<role>.bin`，来源：<BSP/fork>」；
- 命令插件在缺 BL 时报清晰错误，而不是静默失败。

---

## 4. 一致性检查清单（每个命令插件过一遍）

- [ ] `modes` 含 `flash`，`forms.flash.fields` 含 **`device` + `image`**
- [ ] 工具是**原生 CLI**（Win+Linux），或已 vendor 官方 Windows exe，或 `patches/` 提供原生构建
- [ ] 该设备的 BL 二进制在 `boot/<device>/`（或 README 明确缺口）
- [ ] `boot/README.md` 列出每个 bin 的来源 fork
- [ ] 有 `platforms: [linux, windows]`
- [ ] 通过 `python tools/build_plugins.py --check` 与 `dotnet test`

---

## 5. 当前对齐情况

> 图例：✅ 符合；🟡 字段名需归一（device/board/directory/package）；▫️ 资源随板补

| 插件 | device 字段 | image 字段 | 工具原生 | 资源 |
|---|---|---|---|---|
| mtk-genio | `dev`（需 → `device`） | `image` ✅ | mtk-flash ✅ | `boot/x8390/lk.bin` ✅ |
| qcom | `directory`（需 → `device`） | `directory`+qdl | qdl ✅ | `boot/*` ✅ |
| rockchip | —（storage 选） | `image` ✅ | rkdeveloptool ✅ | `boot/MiniLoaderAll.bin` ✅ |
| allwinner-sunxi-fel | —（spiflash offset） | `image` ✅ | sunxi-fel ✅ | `boot/emmc-thunk.bin` ✅ |
| allwinner-xfel | —（address） | `image` ✅ | xfel ✅ | 工具自带 payload |
| raspberry-rpiboot | — | `directory` | rpiboot ✅ | mass-storage-gadget64 ✅ |
| nvidia-tegra | `board` ✅ | `image` ✅ | tegrarcm/tegrarcm_v2 ✅ | `boot/jetson-orin-nx/*` ✅ |
| ti-am62x | — | `image` ✅ | dfu-util 🟡 | tiboot3/tispl/u-boot ▫️ |
| cix | `device` ✅ | `image` ✅ | dd 🟡 | BIOS ▫️ |
| opirv2 | — | `package` | fastboot 🟡 | K1 固件 ▫️ |
| rdk | — | `package` | fastboot 🟡 | hobot-miniboot ▫️ |
| sophgo | — | `image_dir` | usb_dl 🟡 | upgrade.zip ▫️ |
| ascend | `device` ✅ | `image` ✅ | dd / imager 🟡 | OS 镜像 ▫️ |
| amlogic-pyamlboot | — | `image` ✅ | boot-g12.exe ✅ | 17 板 u-boot ✅ |
| unisoc-spd-dump | —（fdl1/fdl2） | — | spd_dump.exe ✅ | `boot/nor_fdl1.bin` ✅ |
| nxp-uuu | —（script） | — | uuu.exe ✅ | img-boot ▫️ |
| samsung-heimdall | `partition` | `image` ✅ | heimdall 🟡 | sboot ▫️ |
| xiaomi / kirin / hisilicon / c905 | `partition` | `image` ✅ | fastboot 🟡 | 固件包 ▫️ |
| loongson | `device` ✅ | `image` ✅ | dd 🟡 | 镜像 ▫️ |

**下一步归一**（把 `dev`/`directory`/`package`/`board`/`partition` 统一成 `device`，并把 `image_dir`/`package` 收敛成 `image`），见 `docs/PLUGINS.md` 字段说明。
