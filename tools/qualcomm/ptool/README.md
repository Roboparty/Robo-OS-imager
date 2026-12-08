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

## 生成 QCS9100 / QCM6490 flat build

```bash
cd examples/plugins/qcom/boot/qcs9100
# 固定镜像时把 GROW_LAST_PARTITION_TO_FILL_DISK 改成 false，保留 rootfs 实际大小
python ../../../../../tools/qualcomm/ptool/ptool.py -x partition_ufs.xml
```

已生成的文件：

- `qcs9100/`：`rawprogram0..4.xml`、`patch0..4.xml`、`gpt_*`、`zeros_*`
- `qcm6490/`：`rawprogram0..5.xml`、`patch0..5.xml`、`gpt_*`、`zeros_*`

## Python 3 修复点

- `2to3` 转换（print、`iter()`）。
- `root.getiterator()` → `root.iter()`。
- `//` 整除、`int()` 转换、`struct.pack('<I', crc)`。
- **每个分区的缩进修复**：原脚本在 Python 3 下把 `CreateGPTPartitionTable`
  的 per-partition 块留在了 `for j` 循环之外，导致 `rawprogram` 只写最后一个
  分区；已把 514-560 行整体缩进 4 空格，`efi/persist/rootfs`、`xbl_a/xbl_b`
  等全部恢复。

## 注意

`partition_ufs.xml` 中的 `GROW_LAST_PARTITION_TO_FILL_DISK=true` 需要磁盘实际
大小；对固定镜像改成 `false`，否则最后一个分区会被写成 0 扇区。
