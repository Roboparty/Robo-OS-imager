# Qualcomm boot binaries (bundled)

Firehose programmer for the Rubik Pi 3 (QCS6490, UFS), shared with the `qcom`
plugin (`../qcom/boot/` holds the full nhlos + rawprogram/patch set).

| File | Purpose |
|------|---------|
| `prog_firehose_ddr.elf`  | Firehose programmer (DDR) |
| `prog_firehose_lite.elf` | Firehose programmer (lite) |

`edl --loader=<this> w <partition> <image>` uses one of these. For a full
rawprogram flash (boot chain LUN 1–6), use the `qcom` plugin or
`../qcom/boot/rawprogram*.xml`.

Same QCS6490/UFS binaries also serve the Radxa and Arduino Qualcomm boards
(Sahara/Firehose is SoC-family specific, not board specific); extra loaders can
be collected in the `wentywenty/edl-bin` repo and dropped here.
