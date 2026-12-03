# 真实工具验证

本页记录用**真实厂商工具**核对过的命令（非 mock）。目标是确认插件命令模板与工具实际 CLI 一致。**未接硬件**，所以只验证到“工具能被正确调用/探测”，不代表真机刷写成功。

## 已验证（命令与工具用法一致）

| 工具 | 版本（测试机） | 插件命令 | 获取方式 |
|---|---|---|---|
| rkdeveloptool | 源码构建（rockchip-linux） | `ld` / `db <loader>` / `cs 1\|2\|9` / `wl 0 <img>` / `ef` / `rd` | 源码编译（libusb+libudev） |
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

验证方法：安装/编译真实工具后，对照其 `--help`/usage 与 `examples/plugins/` 中的命令模板；再用 `--cli run` 调用（无设备时工具报“未找到设备”，说明参数被正确接受）。

## 未安装 / 需另行准备

- `mtkclient`（Python）、`edl`（Python）、`pyamlboot`、`snagboot`：pip/git 获取。
- `spd_dump`、`tegrarcm`：源码构建。
- 各工具所需的 loader / programmer / rawprogram / scatter 等文件需按机型准备。

## 真实效果说明

- **无设备时**：`rkdeveloptool ld` → `not found any devices!`；`fastboot devices`/`dfu-util -l`/`sunxi-fel -l` → 空；插件会明确报“找不到 maskrom / 设备”。
- **有设备且进入正确模式**（maskrom/FEL/EDL/BROM…）时才会真正读写；这些**必须在真机**上验收。
- 部分工具有 dry-run（如 `qdl -n`），可在无设备时预演参数，但最终仍需真机。

## 注意

- 工具版本差异可能改变参数；升级工具后需重新核对模板。
- Windows 下需对应 `.exe` 与驱动（如 Rockchip USB 驱动）；Linux-first 工具见 README 平台说明。
