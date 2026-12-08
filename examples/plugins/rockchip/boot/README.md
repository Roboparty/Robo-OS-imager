# Rockchip boot materials (bundled)

每个目录 `boot/<soc>/loader.bin` 是该 SoC 的 **maskrom 下载 loader**（`LDR ` 格式，
由 DDR init + USB plug + SPL 合并而成），由 `rkdeveloptool db` 下发。

- 覆盖 **43 个 Rockchip SoC**：RK1820、RK3032/3036/3126/3128/3128X/3188/3228/3229/322XH/
  3288/3308/3326/3328/3358/3366/3368/3368H/3399/3399Pro/3506/3528/3538/3562/3566/
  3568/3572/3576/3582/3583/3588/3588S、RK1806/1808、RV1103/1103B/1106/1108/1126/1126B、
  PX30/PX3/PX5。
- `MiniLoaderAll.bin` 是 RK3588 的旧版合并 loader，保留作兜底。

## 来源

- 组件（DDR / usbplug / SPL / BL31 / BL32）：<https://github.com/rockchip-linux/rkbin>
  （本仓库使用 `wentywenty/rkbin` 镜像）。
- 合并工具：`rkbin/tools/boot_merger` 的 Python 实现
  （`radxa/rkbin@adfba59:tools/boot_merger.py`），配套 `rk_mod.py`
  （Rockchip CRC32 + RC4）。在 Windows 上用 Python 直接运行，不需要 WSL。

## 重新生成

```bash
git clone --depth 1 https://github.com/wentywenty/rkbin.git
python boot_merger.py RKBOOT/RK3588MINIALL.ini     # 生成 rk3588_loader_*.bin
# 选哪个 ini 见 manifest 的 deviceDefaults[soc].loader
```

> `rk3066`（RK30）在 rkbin 当前树里缺少 `30_LPDDR2_300MHz_DDR3_300MHz_20130517.bin`
> 和 `rk30usbplug.bin`，暂未生成。`rk1806/loader.bin` 来自 rkbin `img/`，是较旧的
> `BOOT` 头（其余为 `LDR `），`rkdeveloptool db` 兼容两种格式。
