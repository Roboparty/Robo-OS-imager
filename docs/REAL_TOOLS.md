# 真实工具验证

本页记录用**真实厂商工具**核对过的命令（非 mock）。目标是确认插件命令模板与工具实际 CLI 一致。**未接硬件**，所以只验证到“工具能被正确调用/探测”，不代表真机刷写成功。

## 已验证（命令与工具用法一致）

| 工具 | 版本（测试机） | 插件命令 | 获取方式 |
|---|---|---|---|
| rkdeveloptool | 源码构建（rockchip-linux） | `ld` / `db <loader>` / `cs 1\|2\|9` / `wl 0 <img>` / `ef` / `rd` | 源码编译（libusb+libudev） |
| rkflash（Windows） | 源码构建（MSVC，`tools/windows/rockusb/rkflash.c`） | 同上的 rkdeveloptool CLI 子集：`ld` / `db <loader>` / `rci` / `cs <n>` / `wl <lba> <img>` / `rl <lba> <cnt> <out>` / `ef [sectors]` / `rd` | 仓库自带源码；需 Rockchip 官方 `rockusb.sys` 驱动（非 WinUSB），真机 RK3588 整盘刷写验证 |
| fastboot | 36.0.0 | `flash <partition> <file>` | platform-tools / apt |
| dfu-util | 0.9 | `-a <alt> -D <file>` | apt |
| sunxi-fel | d7bbd17 | `-p spiflash-write <addr> <file>` | apt/源码 |
| bmaptool | 3.6 | `copy <image> <device>` | apt（bmap-tools） |
| flashrom | 1.2 | `-p <programmer> -w <file>` | apt |
| heimdall | 1.4.2 | `flash --<partition> <file>` | apt（heimdall-flash） |
| uuu | 1.4.193 | `<cmdlists>`（.lst/脚本） | apt |
| rpiboot | 2022-03 | `-d <directory>` | apt |
| xfel | 1.4.0 | `write <addr> <file>` / `exec <addr>` | 源码（xboot/xfel） |
| qdl | 源码构建（linux-msm） | `<prog.mbn> <program-xml> <patch-xml>` | 源码（meson/ninja，依赖 libusb/libxml2/libzip） |
| mtkclient (`mtk`) | 1.x（git） | `w <partition> <file>` | pip（git+https://github.com/bkerler/mtkclient.git） |
| edl | git | `--loader=<file> w <partition> <file>` | pip（bkerler/edl；用仓库自带 `tools/fix_edl_moduletype.py` 或 `patches/edl-moduletype-import.patch` 修 `ModuleType` 导入顺序） |
| pyamlboot | 1.0.0 | `boot-g12.py <binary>` 等 | pip（pyamlboot） |
| snagboot | 3.1.0 | `snagrecover ...` + `snagflash ...` | pip（snagboot） |
| spd_dump | 源码构建 | 运行后等待设备（`libusb`） | 源码（ilyakurdyukov/spreadtrum_flash） |
| tegrarcm | 源码构建 | `--bct=<bct> --bootloader=<bl> --loadaddr=<addr>` | 源码（需 libcrypto++/libcryptopp） |

验证方法：安装/编译真实工具后，对照其 `--help`/usage 与 `examples/plugins/` 中的命令模板；再用 `--cli run` 调用（无设备时工具报“未找到设备”，说明参数被正确接受）。

## Windows 编译

- 本工程已用 `dotnet publish -c Release -r win-x64 --self-contained true` 验证：产出约 106 MB 目录（含 `robo-os-imager.exe` 与 Avalonia 原生库）。
- CI 在 `windows-latest` 上 build + test 通过。
- 厂商工具需各自提供 Windows 版（`.exe`）与驱动；Linux-first 工具见 README 平台说明。

## 复现构建（Linux）

版本/提交固定在 `tools/tools.lock.json`，用脚本一次构建：

```bash
tools/build-tools.sh --check        # 看哪些可用
tools/build-tools.sh                # 全部
tools/build-tools.sh --only qdl,xfel
```

- 源码构建（rkdeveloptool/xfel/qdl/spd_dump/tegrarcm）与 pip 工具（mtkclient/edl/pyamlboot/snagboot）产物在 `tools/linux/`（已 gitignore）；apt 工具（uuu/rpiboot/heimdall/bmaptool/flashrom/fastboot/dfu-util/sunxi-fel）走系统 PATH。
- 程序会依次在 `<程序目录>/tools/<os>`、`tools/windows`、`tools`、当前目录同理、以及 PATH 查找；从仓库根运行即可直接用 `tools/linux`。
- 安装 edl 后脚本会自动运行 `tools/fix_edl_moduletype.py` 修复上游导入问题。
- CI：GitHub Actions 手动运行 **Vendor Tools** 工作流（`.github/workflows/tools.yml`），可传 `only` 子集；默认构建源码工具并上传 `vendor-tools-linux-x64` 产物。

## 仍需按机型准备的文件

- loader / programmer / BCT / rawprogram / scatter 等机型相关文件。
- Windows 版工具与驱动（如 Rockchip USB 驱动）。

## 真实效果说明

- **无设备时**：`rkdeveloptool ld` → `not found any devices!`；`fastboot devices`/`dfu-util -l`/`sunxi-fel -l` → 空；插件会明确报“找不到 maskrom / 设备”。
- **有设备且进入正确模式**（maskrom/FEL/EDL/BROM…）时才会真正读写；这些**必须在真机**上验收。
- 部分工具有 dry-run（如 `qdl -n`），可在无设备时预演参数，但最终仍需真机。

## 注意

- 工具版本差异可能改变参数；升级工具后需重新核对模板。
- Windows 下需对应 `.exe` 与驱动（如 Rockchip USB 驱动）；Linux-first 工具见 README 平台说明。
