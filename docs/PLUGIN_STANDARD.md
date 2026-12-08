# 插件统一标准（命令插件 / 资源插件）

Robo-OS Imager 的所有厂商后端遵循**同一套标准**：**命令插件（工具）** + **资源插件（BL 二进制）**，两件套缺一不可。目标是：**选好 SoC + 目标设备（版型）+ Armbian `.img`，一键烧录**，CLI 优先，Windows / Linux 原生。

---

## 1. 一句话模型

```
命令插件 = 工具(原生 CLI) + SoC 选择 + 目标设备(版型) + 镜像(image)
资源插件 = 该版型对应的 BootLoader 二进制(boot/<device>/*.bin)，作为版型的附属
```

烧录流程：

```
选 SoC  ──►  选目标设备(版型)
        ──►  资源插件给出该版型的 BL bins + deviceDefaults 默认值
        ──►  命令插件调用原生工具，把 armbian .img 写进该版型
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

### 2.5 SoC 型号（目标设备）—— 主选择轴

GUI/CLI 的主选择是 **厂商 → SoC 型号**。烧录协议和 BL 都是 SoC 级的；板型只用于匹配分区默认值，不出现在主流程。

manifest 字段：

| 字段 | 含义 | 例 |
|---|---|---|
| `socs` | 该工具支持的 **全部 SoC 型号** `[{id,name,family?,bl?}]` | `rk3588` / `Rockchip RK3588` |
| `soc` / `socName` | 主 SoC（兼容单型号插件） | `rk3588` / `Rockchip RK3588` |
| `boards` | 内部版型目录 `[{id,name,soc?,socName?}]`，仅用于默认值/BL 路径 | `orangepi5plus` / `Orange Pi 5 Plus` |

- `socs[].bl=false`：该型号暂无内置 BL，UI 显示 `· 需 BL`，仍可选。
- `boards[].soc`：版型归属的 SoC；内部按 `soc` 自动选一个匹配版型，用户不用选。

运行时的参数：

| option | 含义 |
|---|---|
| `soc` | **选中的 SoC 型号 id（主）** |
| `board` | 内部/可选的版型 id（覆盖默认值和 `boot/<board>/`） |
| `device` | 实际端口 / 块设备 / 扫描到的设备；`device` 是 `choice` 时由 `board`/`soc` 自动派生 |

`deviceDefaults` 的键可以是 `soc`、`board` 或 `"*"`：

```json
"deviceDefaults": {
  "*":       { "storage": "emmc" },
  "rk3588":  { "loader": "boot/MiniLoaderAll.bin" },
  "rk3588s": { "loader": "boot/MiniLoaderAll.bin" }
}
```

应用顺序（用户显式值永远优先）：
`用户 options` → `deviceDefaults[board]` → `deviceDefaults[soc]` → `deviceDefaults["*"]` → 表单字段 `default`。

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
- [ ] 用 `socs` 列出该工具支持的**全部 SoC 型号**（至少 `id` + `name`）
- [ ] `deviceDefaults` 的键是 `"*"`、某个 `socs[].id` 或 `boards[].id`
- [ ] 工具是**原生 CLI**（Win+Linux），或已 vendor 官方 Windows exe，或 `patches/` 提供原生构建
- [ ] 该 SoC 的 BL 二进制在 `boot/<soc>/`（或 `boot/<board>/`；缺口在 README 标注）
- [ ] `boot/README.md` 列出每个 bin 的来源 fork
- [ ] 有 `platforms: [linux, windows]`
- [ ] 通过 `python tools/build_plugins.py --check` 与 `dotnet test`

---

## 5. 当前对齐情况（可执行检查：`python tools/check_plugin_standard.py`）

**30/31 符合**：所有带 write 表单（`flash`/`write`/`spiflash`）的插件都有 `device` + `image`。
**31/31 声明 SoC 型号目录**：`socs` 全量覆盖，共 **650+ 条型号（去重 467 个）**，其中 **100 个可用（87 个内置 BL + 13 个直写）**（`--cli socs` 可查，`bl=false` 显示 `· 需 BL`）。

- ✅ **30 个符合**：MTK · 高通 · RK · 全志 · 树莓派 · 英伟达 · TI · CIX · 地瓜 · opirv2 · 算能 · 晶晨 · 紫光 · NXP · 三星 · 小米 · 麒麟 · 昇腾 · 海思 · 匠芯创 · C905 + `generic-bmaptool/dfu/fastboot/flashrom/snagboot`
- ◻ **SPECIAL（1 个）**（无普通 img-write 表单，不属于「img 烧录」）：
  - `generic-command`：free-form run

> 工具原生性见 `tools/windows/tools.manifest.json`；资源的 BL 见各插件 `boot/<device>/`，缺的按 §3.4 在 README 标注。
