# RoboParty Imager (C#)

RoboParty 的跨平台烧录工具，C# / .NET 10 + Avalonia 重写版。只做两件事：

1. **Rockchip 直刷**：板子进 maskrom → 刷内置 miniloader → 原始字节写 eMMC / SD 镜像。
2. **写 SD/USB 卡**：把本地镜像（`.img` / `.img.xz` / `.img.gz` / `.zip`）写到块设备。

不包含树莓派 OS 列表、在线下载、Pi Connect、定制等上游功能。

## 功能

- GUI（Avalonia），两个页签：`Rockchip (maskrom)`、`Write SD / USB`。
- CLI 模式，便于自动化与测试。
- **内置 miniloader**：`Assets/MiniLoaderAll.bin`（a.k.a. apiloader）。
- **清除 QSPI**：`cs 9` → `ef`。
- 写盘支持 `.xz` / `.gz` / `.zip` 解压，写后回读 SHA256 校验。
- 附带 `99-rk-rockusb.rules`（Linux 下 Rockusb 设备权限）。

## 目录

```
RoboOSImager.csproj      项目文件（net10.0，Avalonia）
Program.cs               GUI / CLI 入口（--cli 走 CLI）
App.axaml(.cs)           Avalonia 应用
MainWindow.axaml(.cs)    主窗口
Cli.cs                   CLI 参数解析
Providers/               IFlashProvider 抽象 + 内置 provider（rockchip / sdcard）
Plugins/                 进程插件发现与适配（JSON 行协议）
Services/
  RkFlashService.cs      调用 rkdeveloptool（ld/db/cs/wl/ef/rd）
  DiskImageWriter.cs      写盘分派（Linux / Windows）
  WindowsRawDisk.cs       Windows 物理盘写入（锁卷/卸载/扇区对齐）
  ImageStreams.cs         .xz/.gz/.zip 解压
  Paths.cs                查找 miniloader / rkdeveloptool
examples/plugins/rockchip/ 示例外部进程插件（默认不加载）
Assets/MiniLoaderAll.bin 内置 miniloader
99-rk-rockusb.rules      Rockusb udev 规则
app.manifest             Windows UAC（requireAdministrator）
```

## 环境要求

- **.NET SDK 10**。
- **rkdeveloptool**（Rockchip 官方开源，GPL-2.0）。本工具以**独立进程**调用它，不链接其代码。
  - 安装到 `PATH`，或用 `RKDEVELOPTOOL` 环境变量 / `--rkdeveloptool` 指定。
  - Windows 需要 `rkdeveloptool.exe`（放在程序同目录或 `tools/`）。
- **Linux**：写 `/dev/sdX` 需 root；`99-rk-rockusb.rules` 装到 `/etc/udev/rules.d/` 后可放宽 maskrom 设备权限。
- **Windows**：写 `\\.\PhysicalDriveN` 需管理员（manifest 已要求 UAC 提权）；maskrom 需先装 Rockchip USB 驱动（`Rockchip_DriverAssitant_*.zip`）。

## 构建与运行

```bash
# GUI
dotnet run

# CLI
dotnet run -- --cli --help

# 发布（示例）
dotnet publish -c Release -r linux-x64 --self-contained true
dotnet publish -c Release -r win-x64   --self-contained true
```

## CLI

```
--cli ld
--cli rkflash --image <raw.img> [--storage emmc|sd] [--loader <bin>] [--rkdeveloptool <path>]
--cli erase-qspi [--loader <bin>] --yes [--rkdeveloptool <path>]
--cli write --image <img[.xz|.gz|.zip]> --device <path> [--verify]
--cli providers            # 列出 provider 及其表单
```

- `rkflash` 的镜像必须是**原始 `.img`**（不要压缩）；默认用内置 `MiniLoaderAll.bin`。
- `erase-qspi` 会清空 SPI NOR，必须加 `--yes`。
- `write` 的 `--device`：Linux 形如 `/dev/sdX`，Windows 形如 `\\.\PhysicalDrive2`。

## Rockchip 烧录流程

```
rkdeveloptool ld            # 等 maskrom（VID 0x2207）
rkdeveloptool db <loader>   # 刷内置 miniloader
rkdeveloptool cs 1|2        # 选 eMMC / SD（可选）
rkdeveloptool wl 0 <image>  # 原始字节写镜像
rkdeveloptool rd            # 复位
```

清除 QSPI：

```
rkdeveloptool ld
rkdeveloptool db <loader>
rkdeveloptool cs 9          # SPINOR
rkdeveloptool ef            # 擦除
rkdeveloptool rd
```

## 写 SD / USB

对块设备直接写解压后的字节流，并可选回读校验：

- Linux：`FileStream` 写 `/dev/sdX`，`Flush(true)` 落盘。
- Windows：打开 `\\.\PhysicalDriveN`，先锁/卸载该盘上的卷，再按扇区对齐写、`FlushFileBuffers`、回读校验。

## 插件

烧录后端通过 `IFlashProvider` 抽象；内置 `rockchip`、`sdcard` 两个 provider，另外支持**外部进程插件**。

- 插件目录：`$ROBOOSIMAGER_PLUGINS`，默认 `<程序目录>/plugins/`。
- 每个插件一个子目录，含 `manifest.json`：

```json
{
  "id": "rockchip",
  "name": "Rockchip (maskrom, process plugin)",
  "apiVersion": 1,
  "exec": "flasher.py",
  "interpreter": "python3",
  "modes": ["flash", "erase-qspi"],
  "forms": [
    {
      "id": "flash",
      "label": "Flash image (eMMC / SD)",
      "fields": [
        { "name": "image", "label": "Image (.img)", "kind": "file", "required": true },
        { "name": "storage", "label": "Storage", "kind": "choice", "default": "emmc", "choices": ["emmc", "sd"] }
      ]
    }
  ]
}
```

- `forms` 可选，用于 GUI 渲染表单；字段 `kind` 支持 `file` / `text` / `bool` / `choice`。不提供时用默认的单个 image 字段。
- 插件 `kind`：
  - `process`（默认）：`exec` 是可执行（可用 `interpreter`），走 JSON 行协议。
  - `command`：manifest 的 `commands`（`mode → 步骤 → argv`）由主程序逐步执行，占位符 `{字段名}` / `{image}` / `{assets}` / `{pluginDir}`；适合包装现成 CLI 工具。
- 插件 id 与内置 provider 相同则**替换**内置实现。
- 协议：一次命令一个进程，stdin 读一行 JSON，stdout 逐行输出 JSON。
  - 请求：`{"cmd":"detect"}` 或 `{"cmd":"flash","mode":...,"image":...,"options":{...}}`
  - 响应：`{"log":...}` / `{"devices":[...]}` / `{"progress":{"percent":..,"message":..}}` / `{"done":true}` / `{"error":...}`
  - 主程序会向 options 注入 `assets`（内置资源目录）和 `pluginDir`。
- 示例见 `examples/plugins/rockchip/`（默认不加载；设 `ROBOOSIMAGER_PLUGINS` 指向它即可启用）。

### 厂商 / 工具支持

| 平台 | 工具 | 协议 | 仓库 | 本项目状态 |
|---|---|---|---|---|
| Rockchip | rkdeveloptool | Maskrom/Loader | https://github.com/rockchip-linux/rkdeveloptool | 内置 provider + 示例进程插件（mock 验证） |
| Qualcomm | qdl | EDL/Firehose | https://github.com/linux-msm/qdl | `examples/plugins/qcom`（进程插件） |
| Qualcomm | edl | EDL/Sahara | https://github.com/bkerler/edl | `examples/plugins/qcom-edl`（命令插件） |
| MediaTek | mtkclient | BROM/Preloader | https://github.com/bkerler/mtkclient | `examples/plugins/mtk`（进程插件） |
| Allwinner | xfel | FEL | https://github.com/xboot/xfel | `examples/plugins/allwinner-xfel`（命令插件） |
| Allwinner | sunxi-fel | FEL | https://github.com/linux-sunxi/sunxi-tools | `examples/plugins/allwinner-sunxi-fel`（命令插件） |
| NXP i.MX | uuu | SDP/Fastboot | https://github.com/nxp-imx/mfgtools | `examples/plugins/nxp-uuu`（命令插件） |
| Amlogic | pyamlboot | USB BootROM | https://github.com/superna9999/pyamlboot | 用 `generic-command` 包装 |
| Raspberry Pi | rpiboot | USB Boot | https://github.com/raspberrypi/usbboot | `examples/plugins/raspberry-rpiboot`（命令插件） |
| NVIDIA Tegra | tegrarcm | RCM | https://github.com/NVIDIA/tegrarcm | 用 `generic-command` 包装（配 l4t_initrd_flash） |
| Unisoc | spd_dump | FDL | https://github.com/ilyakurdyukov/spreadtrum_flash | 用 `generic-command` 包装 |
| Samsung | Heimdall | Download | https://github.com/Benjamin-Dobell/Heimdall | `examples/plugins/samsung-heimdall`（命令插件） |
| 多平台 | snagboot | DFU/SDP/BootROM | https://github.com/bootlin/snagboot | 用 `generic-command` 包装（snagrecover/snagflash） |
| 通用 | fastboot | Fastboot | https://github.com/nmeum/android-tools | `examples/plugins/generic-fastboot`（命令插件） |
| 通用 | dfu-util | USB DFU | https://sourceforge.net/p/dfu-util | `examples/plugins/generic-dfu`（命令插件） |
| 通用 | bmaptool | 块设备 | https://github.com/yoctoproject/bmaptool | `examples/plugins/generic-bmaptool`（命令插件） |
| 通用 | flashrom | SPI/LPC | https://github.com/flashrom/flashrom | `examples/plugins/generic-flashrom`（命令插件） |
| 通用 | 任意 CLI | — | — | `examples/plugins/generic-command`（进程插件，free-form args） |

> 标注“命令插件”的为脚手架，命令模板需按对应工具文档核对；除 Rockchip（mock 验证）外均**未真机验证**。新增厂商无需改主程序：复制 `examples/plugins/<id>/` 改 `manifest.json`（`forms` 描述输入；纯 CLI 工具用 `kind:"command"` + `commands` 模板），或写一个遵循 JSON 行协议的可执行（`kind:"process"`）。

## 测试

```bash
dotnet test tests/RoboOSImager.Tests
```

覆盖：插件表单解析、插件发现（含坏 manifest 跳过）、命令插件占位符替换与执行、`.img.gz` 写盘 + 回读校验。

## 已知限制

- **Windows 裸盘写入未在真机验证**（开发机为 Linux），需在 Windows + 测试盘上验收。
- `.zst/.zstd` 暂不支持，需先解压。
- Rockchip Windows 版 `rkdeveloptool.exe` 与 USB 驱动未随包分发。
- 尚无 deb / AppImage / MSIX / Inno Setup 打包。

## 许可证

- 本工程代码按项目约定发布。
- `rkdeveloptool` 为 **GPL-2.0**，仅作为独立可执行文件被调用（独立进程，不构成链接）。分发二进制时需一并遵守 GPL（提供源码/声明）。
