# Jetson Orin NX（T234）R39.2.1 QSPI 烧录产物

这套文件由 **JetPack 7.2.1（L4T R39.2.1）** 的官方工具链在 x86_64 Linux 上生成：

```bash
export BOARDID=3767 BOARDSKU=0000 FAB=A00 BOARDREV=A.0
sudo ./flash.sh --no-flash --qspi-only p3768-0000-p3767-0000-a0-qspi internal
```

与 `../rcm/`（L4T R36 的 `rcmboot_blob`，只适合 RCM 引导）不同，这里的
`blob.bin` 是 **flash 版**：包含 `mb2_applet`、不含 `boot.img`，大小 24,523,072 B。

| 文件 | 用途 |
|---|---|
| `blob.bin` | flash 版 blob（MB2 + UEFI + `mb2_applet`），24,523,072 B |
| `br_bct_BR.bct` | stage1: BR BCT（8192 B，512 整数倍 → 下发末尾补 ZLP） |
| `mb1_t234_prod_aligned_sigheader.bin.encrypt` | stage1: MB1 |
| `psc_bl1_t234_prod_aligned_sigheader.bin.encrypt` | stage1: PSC BL1 |
| `mb1_bct_MB1_sigheader.bct.encrypt` | stage1: MB1 BCT（非 aligned 版，与厂商命令一致） |
| `mem_rcm_sigheader.bct.encrypt` | stage2: `--download bct_mem` |
| `mem_coldboot_sigheader.bct.encrypt` | QSPI `A_MEM_BCT` 分区用 |
| `flash.xml` | 处理后的分区表（含 `<filename>`，61 个分区） |
| `flash_t234_qspi.xml` | 模板分区表 |

## 流程

```
tegrarcm_v2 --chip 0x23 0 --uid --download bct_br/mb1/psc_bl1/bct_mb1
tegrarcm_v2 --chip 0x23 0 --pollbl --download bct_mem mem_rcm... --download blob blob.bin
# 设备此时应停在 nv3p applet（见 tools/windows/tegrarcm/NV3P_PROTOCOL.md）
tegrarcm_v2 --probe
tegrarcm_v2 --write /spi/0/BCT <file>      # 按 flash.xml 顺序写 A 链
tegrarcm_v2 --reboot coldboot
```

## 真机状态（2026-12-14）

- ✅ stage1 + stage2 全部成功（`BL 1.0.1.17-t234-54845784-9b0d5809`，blob 24.5 MB 全 ACK）。
- ✅ 串口确认 MB2 进入 `Boot-mode : RCM Flash` → `Enter 3p server` → `USB configuration success`。
- ❌ applet 枚举后（`0955:7023`）bulk OUT 全部 NAK；**NVIDIA 原版 `tegrarcm_v2 --ismb2applet`
  在同一台机器上同样失败（`rc=8` / 无限阻塞）**，因此不是本仓库实现的协议问题。
- 结论：该 DM 载板 + 当前 QSPI 布局下 applet 命令循环未启动，需要厂商 BSP/QSPI 镜像或换官方
  SDK Manager 路径复核。

## USB 注意事项（Windows）

- Recovery 口必须**直连主板**，经过 USB Hub 时 applet 枚举不上。
- Windows 需要给 `0955:7023` 绑 WinUSB（Zadig），否则设备显示为 Error。
- blob 下发后设备先用 bootROM 描述符（`7323`），要**端口重枚举**才切到 applet（`7023`）：
  软件等价操作是 `pnputil /disable-device` + `/enable-device`。
