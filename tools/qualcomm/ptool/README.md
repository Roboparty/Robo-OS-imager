# Qualcomm ptool (Python 3 port)

`ptool.py` 是 Qualcomm/Linaro `partitioning_tool` 的 Python 3 移植，用于把
`partition_ufs.xml` / `partition_emmc.xml` 生成 qdl 需要的：

- `rawprogram*.xml`
- `patch*.xml`
- `gpt_main*.bin` / `gpt_backup*.bin` / `gpt_both*.bin` / `gpt_empty*.bin`
- `zeros_*.bin`

## 用法

```bash
python tools/qualcomm/ptool/ptool.py -x partition_ufs.xml
# 只生成某个 LUN：
python tools/qualcomm/ptool/ptool.py -x partition_ufs.xml -p 0
```

输出写到当前目录。

## 来源

- 上游：<https://git.codelinaro.org/linaro/qcomlt/partioning_tool>
- Python 3 兼容处理：`2to3` + `root.getiterator()` → `root.iter()`、`//` 整除、
  int 转换、`struct.pack('<I', crc)`。

## 已知问题（WIP）

当前移植在 **多 LUN** 的 `partition_ufs.xml` 上只把每个 LUN 的**最后一个分区**
写进 `rawprogram*.xml`（`efi/persist`、`xbl_a/xbl_b` 等会丢）。GPT/CRC/分区大小
已经能生成，但 rawprogram 还不能直接用于 qdl。

- 已对 `QCS9100_bootbinaries/partition_ufs.xml` 复现。
- 下一步：修 `CreateGPTPartitionTable` 的 `for j` / `FileToProgram` 循环，
  让每个分区都调用 `UpdateRawProgram`。
- 临时替代：用厂商/发行版自带的 `rawprogram*.xml`（例如 Arduino UNO Q 的
  `armbian/qcombin` 包、Radxa 的 Dragon Q6A flat build）。

## 注意

`partition_ufs.xml` 中的 `GROW_LAST_PARTITION_TO_FILL_DISK=true` 需要磁盘实际
大小；对固定镜像可改成 `false`，否则最后一个分区会被写成 0 扇区。
