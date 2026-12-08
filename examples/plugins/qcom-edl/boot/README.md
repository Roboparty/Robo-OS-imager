# Qualcomm Firehose programmers (bundled)

`edl --loader=<this> w <partition> <image>` 用这里的 Firehose programmer。
按 SoC 分目录：

| 目录 | SoC | 来源 |
|---|---|---|
| `./` | QCS6490 (Rubik Pi 3) | `rubikpi-ai/boot-assets` |
| `qcm6490/` | QCM6490 | Radxa `QCM6490_bootbinaries_00131.zip` |
| `qcs9100/` | QCS9100 / QCS9075 | Radxa `QCS9100_bootbinaries_00131.zip` |

完整 boot chain（xbl/uefi/tz/rawprogram）在 `../qcom/boot/<soc>/`。
这些是 Qualcomm proprietary 二进制，见各目录 `LICENSE.qcom-2`。
