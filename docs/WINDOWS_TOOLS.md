# Windows 工具准备（17 个）

## 快速开始（Windows）

1. 安装 **.NET SDK 10**。
2. 获取并构建：
   ```powershell
   git clone git@github.com:Roboparty/Robo-OS-imager.git
   cd Robo-OS-imager
   dotnet publish -c Release -r win-x64 --self-contained true -o out
   ```
3. 运行 `out\roboparty-imager.exe`（会请求管理员权限）。
4. 厂商工具：把 `xxx.exe` 放进 `out\tools\windows\`（或加入 PATH）。Python 工具：
   ```powershell
   py -3 -m pip install git+https://github.com/bkerler/edl.git
   py -3 -m pip install git+https://github.com/bkerler/mtkclient.git
   py -3 -m pip install pyamlboot
   py -3 tools\fix_edl_moduletype.py
   ```
5. 检查工具：
   ```powershell
   powershell -ExecutionPolicy Bypass -File out\tools\windows\check-tools.ps1
   ```
6. 命令行：
   ```powershell
   out\roboparty-imager.exe --version
   out\roboparty-imager.exe --cli providers
   ```
7. maskrom：装 Rockchip DriverAssistant；写盘目标为 `\\.\PhysicalDriveN`（需管理员）。

主程序是跨平台的；但厂商工具在 Windows 上的可用性不同。这里给出 17 个工具在 Windows 的方案，机器可读清单见 `tools/windows/tools.manifest.json`，检查脚本 `tools/windows/check-tools.ps1`。

## 分类

| 类别 | 含义 | 工具 |
|---|---|---|
| native | 有 Windows `.exe` | uuu、rpiboot、fastboot、dfu-util；flashrom（部分 programmer） |
| native-community | 社区提供的 Windows 构建 | heimdall |
| python | pip 安装，跨平台；需 USB 驱动 | edl、mtkclient、pyamlboot |
| wsl | 建议在 WSL 里跑 | qdl、xfel、sunxi-fel、tegrarcm、spd_dump、snagboot、rkdeveloptool（或社区 exe） |
| none | Windows 上不实用 | bmaptool |

完整 17 行见 `tools/windows/tools.manifest.json`。

## 放置与查找

主程序解析工具时按顺序查找：

1. `<程序目录>/tools/windows/`
2. `<程序目录>/tools/<os>/`
3. `<程序目录>/tools/`
4. `<程序目录>/`
5. `PATH`

所以在 Windows 上，把 `xxx.exe` 直接放进 **`tools\windows\`** 即可被命令插件找到（`ProgramResolver` 会补 `.exe`）。`rkdeveloptool.exe` 也可放程序同目录。

## native

- 下载对应 Windows 版，放入 `tools\windows\`（或加入 PATH）。
- maskrom/EDL 等还需安装厂商 USB 驱动（如 Rockchip DriverAssistant）。

## python（edl / mtkclient / pyamlboot）

```powershell
py -3 -m pip install git+https://github.com/bkerler/edl.git
py -3 -m pip install git+https://github.com/bkerler/mtkclient.git
py -3 -m pip install pyamlboot
# edl 的上游 ModuleType 问题，用仓库自带修复：
py -3 tools\fix_edl_moduletype.py
```

Console 脚本（`edl`、`mtk`、`boot-g12.py`）会装到 Python 的 Scripts 目录，加入 PATH 即可。USB 工具通常需要 libusb/WinUSB 驱动（Zadig）。

## wsl

Linux-first 工具可在 WSL 里用；在 `tools\windows\` 放一个同名 `.cmd` 包装，让主程序当作普通 Windows 工具调用。例如 `qdl.cmd`：

```bat
@echo off
wsl -e qdl %*
```

其他同理：`xfel.cmd` → `wsl -e xfel %*`，`tegrarcm.cmd` → `wsl -e tegrarcm %*`。

## 检查

```powershell
powershell -ExecutionPolicy Bypass -File tools\windows\check-tools.ps1
```

逐项显示 `TOOL / WINDOWS 类别 / 状态`（OK 或 missing）。

## 注意

- 写入 `\\.\PhysicalDriveN` 需管理员；`app.manifest` 已要求 UAC。
- 工具版本会改变参数；升级后需重新核对命令模板。
- bmaptool 依赖 Linux 块设备，Windows 上用内置 `sdcard` 写盘或 WSL。
