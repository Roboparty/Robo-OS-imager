# NVIDIA Jetson Orin (T234) RCM boot materials

`rcm/` 是从 `wentywenty/edk-nvbin`（`jetson-orin-nx/l4t36/rcmboot_blob/`）提取的
官方 L4T 引导件，供原生 Windows `tegrarcm_v2.exe` 使用：

| File | Use |
|---|---|
| `br_bct_BR.bct` | BootROM BCT（8192 B，需要 ZLP 收尾） |
| `mb1_t234_prod_aligned_sigheader.bin.encrypt` | MB1（BCT + PSC） |
| `psc_bl1_t234_prod_aligned_sigheader.bin.encrypt` | PSC BL1 |
| `mb1_bct_MB1_sigheader.bct.encrypt` | MB1 BCT |
| `mem_rcm_sigheader.bct.encrypt` | 内存 BCT |
| `blob.bin` | UEFI + initrd（81,784,257 B），启动后暴露 eMMC 为 USB mass-storage |
| `rcmbootcmd.txt` | 官方两步命令参考 |

## 原生流程（Windows）

`flasher.py` 会：
1. 运行 `tegrarcm_v2` 第一步：`--new_session --uid --download bct_br/mb1/psc_bl1/bct_mb1`
2. 运行第二步：`--pollbl --download bct_mem/blob`
3. 等待板子把 eMMC 暴露成 USB mass-storage
4. 把选中的 `.img` 写到该块设备（`\\.\PhysicalDriveN`）

T234 的 RCM **没有消息帧**：prom 直接在 bulk OUT 读裸字节；镜像长度是 512 的
整数倍时（`br_bct_BR.bct` = 8192）必须以 ZLP 结束。详见
`tools/windows/tegrarcm/PROTOCOL.md`。

> 已验证：Jetson Orin NX 16GB（`0955:7323`）RCM 下载 + 存储暴露。
