# Qualcomm boot assets (bundled)

高通 BootLoader / Firehose / flat build。按 SoC/板型分目录：

| 目录 | SoC | 内容 | 来源 |
|---|---|---|---|
| `./`（根） | QCS6490 | Rubik Pi 3 UFS flat build：`xbl.elf`、`uefi.elf`、`tz.mbn`、`prog_firehose_*.elf`、`rawprogram*.xml`、`patch*.xml` | `rubikpi-ai/boot-assets`（`qli2.1.1`） |
| `dragon-q6a/` | QCS6490 | Radxa Dragon Q6A **SPI-NOR** flat build（含 `xbl.elf` / `uefi` / `tz` / `rawprogram0.xml`） | Radxa `dragon-q6a_flat_build_wp_260916.zip` |
| `qcm6490/` | QCM6490 | `xbl.elf`、`uefi.elf`、`tz.mbn`、`prog_firehose_*.elf`、`partition_*.xml` | Radxa `QCM6490_bootbinaries_00131.zip` |
| `qcs9100/` | QCS9100 / QCS9075 | `xbl.elf`、`uefi.elf`、`tz.mbn`、`prog_firehose_*.elf`、`partition_*.xml`、`sail_nor/` | Radxa `QCS9100_bootbinaries_00131.zip` |
| `arduino-uno-q/` | QRB2210 | Arduino UNO Q 完整 EDL 包：`xbl.elf`、`tz.mbn`、`abl.elf`、`hyp.mbn`、`rpm.mbn`、`rawprogram0.xml`、`patch0.xml`、`prog_firehose_ddr.elf` | `armbian/qcombin`（`Agatti/arduino-uno-q/`） |

## 来源（Radxa 公开下载）

```
https://dl.radxa.com/users/dev/radxa-dragon/qli-2.1.1/radxa-dragon-q6a/
https://dl.radxa.com/users/dev/radxa-dragon/qli-2.1.1/radxa-airbox-q900/firmware-boot/00131/
https://dl.radxa.com/users/dev/radxa-dragon/qli-2.1.1/radxa-vmarc-q9075-io/firmware-boot/00131/
https://github.com/armbian/qcombin (Agatti/arduino-uno-q, Agatti/prog_firehose_ddr.elf)
```

- `QCS9100_bootbinaries_00131.zip` 同时覆盖 **QCS9100 / QCS9075**（同一 bootbinaries）。
- `QCS9100_bootbinaries` 的 UFS 分区描述在 `partition_ufs.xml`；生成
  `rawprogram*.xml` 需要 Qualcomm `ptool`（`gen_partition.py` + `ptool.py`）。
  `sail_nor/` 已带 SPI-NOR 的 `rawprogram0.xml` + `patch0.xml`。
- 这些是 **Qualcomm Technologies Inc. Proprietary** 二进制，
  每个目录随附 `LICENSE.qcom-2` / `LICENSE.txt`，使用前请阅读。

## 用 qdl 刷（`qcom` 插件）

```bash
# Rubik Pi 3 / QCS6490（UFS）
robo-os-imager --cli run --provider qcom --mode flash \
  --image rootfs.img --opt soc=qcs6490 --opt directory=boot

# Dragon Q6A / QCS6490（SPI-NOR）
robo-os-imager --cli run --provider qcom --mode flash \
  --image rootfs.img --opt soc=qcs6490 --opt board=dragon-q6a

# QCS9100 / QCS9075（UFS；先生成 rawprogram）
robo-os-imager --cli run --provider qcom --mode flash \
  --image rootfs.img --opt soc=qcs9100 --opt directory=boot/qcs9100
```
