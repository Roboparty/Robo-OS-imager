# 烧录指南：厂商 → SoC 型号 → 一键烧录

本文按「**选厂商 → 选 SoC 型号 → 选 `.img` → Run**」的流程。烧录协议和 BootLoader 都是 **SoC 级**的，所以主流程只选 SoC；板型（Orange Pi 5 Plus 等）只在内部用于匹配分区/默认值，不出现在界面上。

> 统一标准见 [PLUGIN_STANDARD.md](PLUGIN_STANDARD.md)；工具来源见 [REAL_TOOLS.md](REAL_TOOLS.md) / [WINDOWS_TOOLS.md](WINDOWS_TOOLS.md)。

---

## 1. 选择流程

| 层级 | 含义 | manifest 字段 | 例 |
|---|---|---|---|
| **厂商 / 平台** | 烧录工具 | 插件 id | `rockchip` · `mtk-genio` · `qcom-edl` |
| **目标设备** | **SoC 型号** | `socs[]` | `rk3588` · `mt8390` · `qcs6490` |

- 「目标设备」下拉 = **该厂商全部 SoC 型号**，带筛选框（输入 `3588` / `orin` / `genio` 即可过滤）。
- 没有内置 BL 的型号显示 `· 需 BL`，仍可选，但需要把 BootLoader 放进 `boot/`。
- 板型自动匹配：内部按 SoC 选一个版型来取 `deviceDefaults` 和 `boot/<board>/`，用户无需选择；需要覆盖时用 `--opt board=<id>`。

### GUI

```
烧录方式：连着板卡烧录
厂商 / 平台：Rockchip (maskrom, process plugin)
目标设备（SoC 型号）：[筛选框] RK3588
已连接设备：扫描设备（可选，自动填入端口/块设备）
镜像：/path/to/armbian.img
Run
```

### CLI

```bash
# 查看所有厂商的 SoC 型号目录
robo-os-imager --cli socs

# 直接按 SoC 烧录
robo-os-imager --cli run --provider rockchip --mode flash \
    --image armbian.img --opt soc=rk3588

# 需要端口的插件（串口/块设备）
robo-os-imager --cli run --provider mtk --mode write \
    --image boot.img --opt soc=mt8390 --opt device=/dev/ttyUSB0

# 写 SD/USB
robo-os-imager --cli run --provider raspberry-rpiboot --mode flash \
    --image armbian.img --opt soc=bcm2712 --opt device=/dev/sdX
```

`--opt soc=<id>` 选 SoC；`--opt board=<id>` 是可选的内部覆盖；`--opt device=<port>` 是实际端口/块设备。

---

## 2. SoC 覆盖

当前共 **650+ 条 SoC 型号（按工具去重后 467 个）**，其中 **100 个型号可用（87 个内置 BL + 13 个直写）**。按厂商/工具分组：

| 厂商 / 插件 | SoC 数 | 代表型号 | 已内置 BL（`bl=true`） |
|---|---:|---|---|
| Rockchip `rockchip` | 44 | RK3588 · RK3588S · RK3568 · RK3399 · RK3328 · RV1126 · PX30 | **43**（RK3066 缺组件） |
| MediaTek `mtk` / `mtk-genio` | 62 | MT8390 · MT8395 · MT8195 · MT8183 · MT6765 · MT6893 | MT8390 · MT8395 |
| Qualcomm `qcom` / `qcom-edl` | 93 | QCS6490 · QCM6490 · QCS9100 · QCS9075 · QRB2210 · SM8550 · SM8650 · SDM845 | QCS6490 · QCM6490 · QCS9100 · QCS9075 · QRB2210 |
| Allwinner `allwinner-*` | 38 | A733 · A523 · A527 · H616 · H618 · H700 · T527 · D1 | A523 · A733 |
| Amlogic `amlogic-pyamlboot` | 28 | S905X · S905X3 · S912 · S922X · A311D · T972 · C308L | S905X · S905X2 · S905X3 · S905D · S905D3 · S912 · S922X · A311D · S805X |
| Amlogic STB `c905` | 3 | C905 · C908 · C908X | — |
| NVIDIA `nvidia-tegra` | 7 | T234 (Orin) · T194 (Xavier) · T186 · T124 · T20 | T234（Orin NX） |
| TI `ti-am62x` | 32 | AM6254 · AM6232 · AM62A7 · AM6442 · AM3358 · AM5728 | AM62x 全系（10） |
| NXP `nxp-uuu` | 20 | i.MX 8M Plus · i.MX 8M Mini · i.MX 8QuadMax · i.MX 93 · i.MX 95 | —（板级 BSP） |
| SOPHGO `sophgo` | 10 | CV1800B · CV1812H · SG2002 · SG2042 | CV18xx（6） |
| CIX `cix` | 2 | CD8180 (P1) · CD8160 (P1S) | CD8180 · CD8160 |
| D-Robotics `rdk` | 3 | X5 · X3 · S100 | X5 · X3 |
| SpacemiT `opirv2` | 2 | K1 · K1 Pro | K1 |
| ArtInChip `artinchip` | 6 | D211 · D213 · D223 · D133 · G102 | —（SDK build） |
| Unisoc `unisoc-spd-dump` | 21 | T117 · T606 · T610 · T616 · T618 · T760 · SC9863A | T117 |
| HiSilicon `hisilicon` | 19 | Hi3798 · Hi3798M · Hi3519 · Hi3559 | —（设备固件） |
| HiSilicon `kirin` | 21 | Kirin 990 · 9000 · 9000S · 970 · 960 | —（设备固件） |
| Samsung `samsung-heimdall` | 36 | Exynos 990 · 9820 · 9810 · 8895 · 2200 · 2400 | —（官方固件） |
| Snapdragon `xiaomi` | 13 | SM8550 · SM8650 · SDM845 · MT6983 | —（设备固件） |
| Loongson `loongson` | 7 | 2K1000 · 3A5000 · 3A6000 | 直写（无需 BL） |
| Ascend `ascend` | 6 | 310 · 310P · 610 · 910B | 直写（无需 BL） |
| Broadcom `raspberry-rpiboot` | 6 | BCM2712 (Pi5/CM5) · BCM2711 (Pi4/CM4) · BCM2837 | BCM2712 · BCM2711 |
| Generic `generic-*` | 1 | 任意 | — |

> 型号清单是**可扩展数据**：在插件 manifest 的 `socs` 数组里加一行即可，不需要改代码。

---

## 3. 各平台烧录流程

### Rockchip（Maskrom → Loader → UFI 写 LBA）

> ✅ 已在 **Orange Pi 5 Plus（RK3588）** 真机验证：整盘写入 `robo-os_27.02.0 ... _Orangepi5-plus_...img`。
> ⚠️ Windows 下**必须使用 Rockchip 官方 `rockusb.sys` 驱动**（`tools/windows/Rockchip_DriverAssitant_v5.12/`，`pnputil /add-driver rockusb.inf /install`），**不能用 WinUSB/Zadig**：
> RK3588 bootROM 的 `0x0471/0x0472` vendor 控制请求在 WinUSB 下会一直 NAK（`rkdeveloptool` 表现为 `Creating Comm Object failed` 后卡死或超时；RKDevTool 表现为 `Boot_VendorRequest-->DeviceIoControl failed`）。
> 若曾用 libwdi/WinUSB 绑定过 `2207:350b`，先用 `pnputil /add-driver ...\rockusb.inf /install` 切回 `Service=Rockusb`，再给板子断电重新上电（切驱动后 Windows 需要重新枚举）。

1. 板子进 Maskrom：断电 → 按住 RECOVERY/MASKROM 键 → 上电并插 USB → 约 3 秒后松开。`rkflash ld` 应显示 `Vid=0x2207,Pid=0x350b ... Maskrom`。
2. Windows 用原生 `rkflash.exe`（`tools/windows/rockusb/rkflash.exe`，MSVC 编译，插件会自动调用）：
   ```
   rkflash ld
   rkflash db boot/rk3588/loader.bin      # 通过 DeviceIoControl 0x8000A000/0x8000A004 下发 0x0471/0x0472 条目（CRC-CCITT）
   rkflash cs 1                           # eMMC
   rkflash wl 0 <整套磁盘镜像.img>          # Loader 模式 \PIPE00(bulk IN)/\PIPE01(bulk OUT) UFI WRITE_LBA(0x15)
   rkflash rd
   ```
   - 其他命令：`rci`（READ_CHIP_INFO）、`rl <lba> <count> <out>`（READ_LBA）、`ef [sectors]`（ERASE_LBA）。
   - 不带 `soc` 的整盘 `.img`（含 sector 64 的 RKNS IDBlock + GPT + rootfs）从 LBA 0 整盘写即可；`rkflash` 每次 `WRITE_LBA` 默认 128 扇区（64 KiB），RK3588 + eMMC 实测约 20–25 MB/s。
3. Linux/macOS 仍用 `rkdeveloptool`（libusb）：`rkdeveloptool db boot/<soc>/loader.bin`、`cs 1`、`wl 0 <img>`、`rd`。

### MediaTek（BROM → DA → fastboot）

> ✅ 已在 **MT8390 / X8390 EVK** 真机验证：Armbian `7.3.7-edge-genio` 启动成功（DA = `boot/x8390/lk.bin`）。
1. 板子进 BROM/Preloader。
2. `mtk-flash` 下发对应 SoC 的 `lk.bin`（MT8390 → `boot/x8390/`，MT8395 → `boot/radxa-nio-12l/`）。
3. 进入 fastboot 后写分区/系统镜像。

### Qualcomm（EDL 9008 → Firehose）
1. 板子进 EDL（9008）。Rubik Pi 3：断电 → 按住 **EDL** → 插 12V → 插 USB-C（port 5）→ 3 秒后松手
   （老版本再按一下 `PWR`）。正常枚举为 `05c6:9008`。
2. Windows 驱动必须用 **WinUSB**（官方要求）：
   - Qualcomm QDLoader 串口驱动（QUD，出现在 COM 口）会让 `qdl` 打不开设备；
   - Zadig → 选 `05c6:9008` → **WinUSB** → Replace Driver → **重新插拔/重进 EDL** 让驱动生效；
   - 自检：`libusb_open` 返回 `LIBUSB_ERROR_ACCESS` = 驱动未生效或旧句柄未释放。
3. 烧录（UFS）：
   ```
   qdl -s ufs prog_firehose_ddr.elf rawprogram0.xml ... rawprogram6.xml patch1.xml ... patch6.xml
   ```
   - `rawprogram0` 写整盘系统镜像（`label="disk"`，5.3 GB）；
   - `rawprogram1..6` 写 bootloader / GPT（7 个 UFS LUN，扇区 4096）；
   - 完成标志：`78 patches applied` + `partition N is now bootable`。
4. 拔插 12V 正常启动，默认账号 `ubuntu/ubuntu`（首次登录强制改密码）。

镜像/工具来源：
- Ubuntu 24.04 FlatBuild：Canonical / Thundercomm 的 Rubik Pi 3 下载页（`QLI.<ver>-ubuntu-rubikpi3-nhlos-bins-*.tar.gz`）；
- 官方 QDL：同页 `QDL_<ver>_Win_x64.zip`（`qdl.exe`，需要 WinUSB）。

#### 一键刷整盘 Robo-OS 镜像（qcom 插件 `imageprep`）

把 512 字节扇区的整盘 `.img` 交给 qcom 插件即可，不用手工跑 `image_to_rawprogram` / `ext4patch`：

```
robo-os-imager --cli run --provider qcom --mode flash \
    --image robo-os_27.02.0-trunk-2.0.5_Rubikpi-3_noble_edge_7.3.1_xfce_desktop.img \
    --opt directory=<QLI FlatBuild 目录> --opt storage=ufs
```

`examples/plugins/qcom/imageprep.py`（`flasher.py` 在收到 `image` 时自动调用）会在 FlatBuild 目录里生成并在一次 qdl 调用里按顺序写入：

| 文件 | 作用 |
|---|---|
| `prep_gpt_primary0.bin` / `prep_gpt_backup0.bin` | 4K GPT（按真实盘容量 29,976,576 LBA，备份 GPT 在盘尾；非 4K 对齐的尾零头向下取整丢掉） |
| `prep_efi.img` / `prep_rootfs.img` | 从镜像里按分区切出来的载荷（原字节，rootfs 里只改两个文本文件） |
| `prep_rawprogram0.xml` | PrimaryGPT + 各分区 + BackupGPT（其余 `rawprogram1..N.xml`、`patch*.xml` 仍取 FlatBuild 目录的） |

同时对 rootfs 载荷做两处修补（保持 inode 大小与块布局，写回原块）：

1. `/boot/grub/grub.cfg` 含 `devicetree`/`save_env`/`recordfail` 时，替换成**只读最小配置**
   （`search --fs-uuid` + `linux /boot/vmlinuz-<ver> root=UUID=… rw console=ttyMSM0,115200n8 earlycon
   ignore_loglevel pcie_pme=nomsi pcie_aspm=off systemd.mask=boot-efi.mount module_blacklist=…` + `initrd` + `boot`；
   kernel/initrd 名与 ext4 UUID 从镜像里读）；
2. `/etc/fstab` 里挂 `/boot/efi` 的行删掉（4K 逻辑扇区设备上 Linux 挂不了 512 扇区 FAT）。

结果缓存在 FlatBuild 目录（`prep_state.json` 记录镜像大小/mtime），重复刷同一镜像直接复用、秒开。
可用 `--opt disk_sectors=<N>` 覆盖目标盘大小（默认 QCS6490 Rubik Pi 3 UFS LUN0 = 29976576）。
`imageprep.py` 自包含（纯标准库），测试见 `tests/test_qualcomm_tools.py`（`test_imageprep_*`）。

#### 镜像扇区大小必须匹配（4096 vs 512）

UFS 的逻辑扇区是 **4096 B**，所以镜像的 GPT 必须落在字节偏移 **4096**（LBA1）。
上游发行版/厂商镜像常按 **512 B 扇区** 制作，GPT 落在偏移 512，直接 `qdl -s ufs` 写进去后：

- UEFI 找不到分区表 → 串口停在 `UEFI End` 之后再无输出；或
- EDK2 堆被踩坏 → `alloc magic is broken at 0x...: ...` + `Aborted. Press any key to exit.`

两种症状都不会提到“分区”，极易误判成 bootloader / 固件问题。判断方法（看前 4 KB）：

```
偏移 512  = "EFI PART"  -> 512 B 扇区布局（不能直接写 UFS）
偏移 4096 = "EFI PART"  -> 4096 B 扇区布局（可以直接写 UFS）
```

- 插件已内置预检：`examples/plugins/qcom/flasher.py::sector_layout_problems()`
  在实际写盘前会拒绝 512 布局的整盘镜像，并给出转换命令。
- 转换（只改 GPT 元数据，分区数据一字节不动；分区必须 4K 对齐，否则拒绝）：

  ```
  python tools/qualcomm/gpt_sector_convert.py IMAGE.img --to 4096 --out IMAGE-4k.img
  python tools/qualcomm/gpt_sector_convert.py IMAGE.img --to 4096 --in-place --backup
  ```

- **推荐做法：按真实盘容量生成 rawprogram**（`tools/qualcomm/image_to_rawprogram.py`）。
  上面的整盘转换还有一个隐患：镜像的备份 GPT 落在**镜像末尾**，但真实 UFS 是 128 GB，
  镜像只有 13 GB，于是 `AlternateLBA` 会指到盘外（EDK2 可能直接
  `alloc magic is broken`）。这个工具把备份 GPT 放到**真实盘尾**，并按原字节偏移
  分区分段写（镜像不用拷贝、不用转换）：

  ```
  # 板上取真实容量（512 字节单位）：cat /sys/block/sda/size   -> 239812608
  # 除以 (4096/512)=8 得到 4K LBA 数 -> 29976576
  python tools/qualcomm/image_to_rawprogram.py DISK.img \
      --disk-sectors 29976576 --sector 4096 --out-dir <flatbuild 目录> --split-out <同上>
  qdl -s ufs prog_firehose_ddr.elf rawprogram0.xml rawprogram1..6.xml patch1..6.xml
  ```

  **必须带 `--split-out`**：QDL 2.8 不按 `file_sector_offset` 处理，会打印
  `image too big for <label> truncated to <n>`（甚至 truncate 成负数）然后写坏数据。
  `--split-out` 把各分区载荷拆成独立文件（`efi.img` / `rootfs.img`），
  rawprogram 里 `file_sector_offset="0"`，就是标准 Thundercomm 写法。
  拆分只读一次源镜像，13 GB 复制约几分钟。

  产物：`gpt_primary0.bin`（MBR + 主 GPT）、`gpt_backup0.bin`（备份 GPT）、
  `rawprogram0.xml`（GPT + 各分区载荷，`file_sector_offset` 直接指向原镜像）。
- 自检：`python tests/test_qualcomm_tools.py`
- 另一种更彻底的做法：用 `tools/qualcomm/ptool/ptool.py` 从 `partition_ufs.xml`
  直接生成 4K 的 `rawprogram*.xml` + `gpt_*.bin`，再按分区写（不写整盘）。

排错：
- `qud: no Qualcomm COM ports found` + `qdl: unable to open USB device` 死循环 → 驱动/句柄问题（见第 2 步）。
- 设备已在 `QUSB_BULK_...`（Firehose）时，`qdl` 需要从 Sahara 起步 → 重新进一次 EDL。
- `edl-ng` 会被**残留 COM 端口**干扰（`CreateFile(COM26) failed: error 5`）→ 在设备管理器“显示隐藏设备”里删掉旧的 QDLoader 串口。
- 确认写的是 UFS：XBL 日志 `Boot Interface: UFS` / `UFS INQUIRY ID: SKhynix ...`；Linux 里根分区为 `sda*`。
  Rubik Pi 3 的 M.2 是 PCIe 扩展位，不参与启动。

#### Rubik Pi 3（QCS6490）启动链的五个硬约束

真机上逐个踩出来的，全部有日志证据，换机器/换镜像前先对照：

1. **GPT 必须按真实盘容量生成**（`AlternateLBA` = 盘尾）。
   `image_to_rawprogram.py --disk-sectors <盘 LBA 数>`。`AlternateLBA=0` 或落在镜像末尾
   都会让 EDK2 在分区扫描时堆崩：`alloc magic is broken at 0x...: ...` → `Aborted. Press any key to exit.`
2. **ESP 的 FAT 必须是 512 字节扇区**。换成 `mkfs.vfat -S 4096` 后 UEFI 立刻
   `alloc magic is broken`（同样是堆崩，连 GRUB 都到不了）。
   厂商镜像里的 `ARMBI_EFI` / `system-boot` 都是 512 扇区，就是这个原因。
3. **Linux 侧不要挂 ESP**。UFS 逻辑扇区 4096，vfat 驱动会拒绝 512 扇区 FAT：
   `FAT-fs (sda1): logical sector size too small for device (logical sector size = 512)`
   → `boot-efi.mount` 失败 → `local-fs.target` 依赖失败 → **emergency mode**。
   ESP 只在 UEFI 阶段被读，内核/initrd/grub.cfg 都在 rootfs 上，fstab 里删掉该行即可。
4. **Armbian 的 GRUB 不能执行它自己的 `grub.cfg`**（这套 4K UFS 上）：
   - `save_env`（`recordfail` 分支）要**写 ext4**，GRUB ext2fs 写路径在 4096 块上越界 →
     固件堆被写坏（`alloc magic is broken`，报错值每次完全相同 `0x323670315f6338`，确定性）；
   - `devicetree` 命令（`fdt.mod`）走 EDK2 `EFI_DT_FIXUP_PROTOCOL` 安装 FDT 配置表，
     同样触发同一处堆崩。
   可用做法：手写一个**只读**的最小 `grub.cfg`（无 `recordfail`/`save_env`/`devicetree`），
   直接 `search --fs-uuid` + `linux` + `initrd` + `boot`。
5. **固件 DTB 不能直接喂 Armbian 7.3.1-edge**。UEFI 自带的那份 DTB 把 CoreSight funnel、
   LPASS（`lpassaudiocc_sc7280`）、相机/GPU 时钟都标成可用，probe 时去写没上电的寄存器：
   - `lpassaudiocc`/`pinctrl_lpass_lpi` → `Internal error: synchronous external abort`（杀掉任务）
   - `coresight_funnel` → `Kernel panic - not syncing: Asynchronous SError Interrupt`
   → PMIC `PM: Reset by PSHOLD` / `Hard Reset`（看起来像"电源问题"，实际是 SError）
   绕法：`module_blacklist=coresight,...,lpassaudiocc_sc7280,pinctrl_lpass_lpi,camcc_sc7280,
   disp_cc_sc7280,videocc_sc7280,gpucc_sc7280,qcom_q6v5_pas,msm,venus_core,video_codec`。
   正解是用 Armbian 自己的 `qcs6490-thundercomm-rubikpi3.dtb`，但 `devicetree` 在本固件上会崩（见第 4 条）。
   构建侧（`Roboparty/roboparty_build`，`d50303bf2`）的现状：`rubikpi-3` 设
   `GRUB_WITH_DTB_DEPLOY="no"`（`extensions/grub-with-dtb.sh` 开关，不部署 `/boot/armbian-dtb-*`，
   `grub.cfg` 不再出 `devicetree`），并用 `packages/bsp/rubikpi-3/patch-vendor-dtb.sh` +
   `a-overlay.dtso` 把 PM7250B 的 `typec@1500` / `usb-vbus-regulator@1100` / `regulator-vph-pwr`
   合进 `dtb.bin`（`dtb_a` 分区），由固件把这份 DTB 交给内核。**该路径尚未在板上验证完成**，
   状态见 `docs/SOC_STATUS.md`。

附带两条经验：
- **别在脏 FS 上直接写块**：崩溃掉电后 initramfs 的 `fsck -a` 会重放 journal，把你裸写的
  文件内容回滚成旧数据。要给 rootfs 打小补丁（`tools/ext4patch.py`），先保证上一次是**干净关机**。
- 复位元凶区分：`PM: Reset by PSHOLD` + `Hard Reset` = SoC 侧致命异常松了 PS_HOLD（不是软件 reboot）；
  软件 reboot 会打印 `reboot: Restarting system`。

### 全志（FEL）
1. 板子进 FEL。
2. `sunxi-fel` / `xfel` 下发 `emmc-thunk.bin`（sun60iw2：A523/A733），再写 eMMC/SPI。

### Amlogic（pyamlboot）
1. 板子进 USB Burn 模式。
2. `boot-g12` 下发对应板型的 `u-boot.bin*`，进入 U-Boot 后写 eMMC/SD。

### NVIDIA Jetson（RCM / tegrarcm_v2 原生）
1. 板子进 RCM（按住 Recovery 上电），USB 识别为 `NVIDIA APX`（VID 0955）。
   Recovery 口**必须直连主机**——经过 USB Hub 时 applet 枚举不上。
2. `tegrarcm_v2` 两步下发：stage1 `bct_br → mb1 → psc_bl1 → bct_mb1`，
   stage2 `pollbl → bct_mem → blob`。T234 没有 RCM 帧，bootROM 直接读 bulk OUT 裸字节；
   长度是 512 整数倍时补 ZLP 收尾。
3. blob 启动后进入 **nv3p applet**（`0955:7023`，接口 `ff/ff/ff` + 两个 bulk 端点），
   由 `tegrarcm_v2 --write/--erase/--reboot` 按 `/<dev>/<inst>/<name>` 写分区（协议见
   `tools/windows/tegrarcm/NV3P_PROTOCOL.md`）。
   - **blob 必须是 flash 版**（含 `mb2_applet`，R39.2.1 为 24,523,072 B）；
     L4T 的 `rcmboot_blob`（81 MB）只会引导进 UEFI，不会停 applet。
   - Windows 需给 `0955:7023` 绑 WinUSB（Zadig）；设备要**端口重枚举**才会从
     `7323` 切到 `7023`（软件等价：`pnputil /disable-device` + `/enable-device`）。
4. QSPI 布局与签名分区镜像用官方工具链生成一次后 vendor 进插件：
   `boot/jetson-orin-nx/rcm-r39/`（含 `flash.xml`、`qspi_write_list.txt` 与生成说明）。

> ✅ RCM 两段已在 **Jetson Orin NX 16GB**（`0955:7323`）多次验证（`BL 1.0.1.17`，blob 24.5 MB 全 ACK）。
> ⚠️ DM-ORIN NX 载板上 applet 枚举成 `7023` 后不服务 bulk OUT：**NVIDIA 原版
> `tegrarcm_v2 --ismb2applet` 在同一台机器上同样失败（`rc=8`/无限阻塞）**，
> 属载板 + JP7 flash blob 的兼容问题，不是本仓库实现问题。

### TI AM62x（DFU）
1. 板子进 DFU。
2. `dfu-util` 下发 `tiboot3.bin` → `tispl.bin` → `u-boot.img`，再写 eMMC/SD。

### 树莓派 CM（rpiboot）

> ✅ BCM2712（CM5 / Pi5）已在 **Windows 原生**真机验证：`robo-os ...Rpi-cm5...img`（9.02 GiB）
> 写入 eMMC，回读 SHA256 一致（`verify ok`），从 eMMC 正常启动。完整步骤见
> **[CM5_FLASH.md](CM5_FLASH.md)**（含驱动、`nRPIBOOT=GPIO20`、排错）。

1. **进 USB Boot**（上电前就位）：把 `nRPIBOOT`/`EMMC_DISABLE` 拉低——**CM5 是 BCM2712 GPIO 20**
   （CM4 是 GPIO 40）；官方 CM5 IO Board 是 J2 跳线；USB-C 从 slave 口接主机；最后上电。
2. **Windows 驱动**：USB Boot 时枚举为 `BCM2712 Boot`（`VID_0A5C&PID_2712`）。必须用 **Zadig**
   给它绑 **WinUSB**，否则 rpiboot 报 `failed to initialize device` 并卡在 `Waiting for ...2712`。
3. **暴露 eMMC**：`rpiboot -d mass-storage-gadget64`（Linux gadget，**eMMC+NVMe** 都能暴露，
   带调试串口）。gadget 起来后 eMMC 变成 `mmcblk0` → Linux `/dev/sdX` / Windows `\\.\PhysicalDriveN`。
4. **写盘**：此时是普通 USB 盘，用 `--cli write`（或 GUI `Write SD / USB`，走 `WindowsRawDisk`）：
   `robo-os-imager --cli write --image <img> --device \\.\PhysicalDriveN --verify`。
   ⚠️ 别用 `raspberry-rpiboot` 的 `flash` 模式——它会再跑 rpiboot，而设备已不是 USB Boot 模式。
5. **启动**：拔 `nRPIBOOT` 跳线 → 断电重上电 → 从 eMMC 启动。

### CIX / RDK / OPi RV2 / SOPHGO
- CIX：内置写盘写 SD/NVMe；EFI 更新包在 `boot/opi6plus/`，P1/P1S 固件在 `boot/cd8180/`、`boot/cd8160/`。
- RDK X5 / X3：`fastboot` 写 `boot/<soc>/miniboot.img` + system。
- OPi RV2（K1）：`fastboot stage FSBL.bin` → `u-boot-opensbi.itb` → 写 GPT/bootinfo/env/rootfs。
- SOPHGO Duo：`usb_dl -c cv181x -i boot/duo`。

### 紫光（spd_dump）
1. 板子进 SPD 下载模式。
2. `spd_dump exec fdl boot/t117_fdl1.bin ...` 后写分区。

---

## 4. 默认值机制

`deviceDefaults` 的键可以是 **SoC id**（主）或 **板型 id**（可选覆盖），`"*"` 兜底：

```json
"deviceDefaults": {
  "*":      { "storage": "emmc" },
  "rk3588": { "loader": "boot/MiniLoaderAll.bin" },
  "rk3588s": { "loader": "boot/MiniLoaderAll.bin" }
}
```

应用顺序（**用户显式值永远优先**）：

```
用户参数 → deviceDefaults[board] → deviceDefaults[soc] → deviceDefaults["*"] → 表单 default
```

- 主流程传 `soc`；内部自动选一个匹配的 `board`（用于 `boot/<board>/` 和板级覆盖）。
- `--opt board=<id>` 可显式覆盖。

---

## 5. 资源缺口（已扫描完所有 wentywenty 资源仓库）

已从 `rkbin / mtkbin / boot-assets / pyamlboot / usbboot / edk-nvbin /
hobot-miniboot / x5-hobot-miniboot / CIX edk2-non-osi / edk2-platforms` 提取：
**100 个唯一可用型号（87 个内置 BL + 13 个直写）**。剩余 **367 个唯一型号**没有可直接分发的 BL：

| 厂商 / 插件 | 缺 BL 的型号 | 卡点 |
|---|---:|---|
| MediaTek `mtk` / `mtk-genio` | 60 / 62 | `mtkbin` 只有 MT8390/MT8395；其余 DA/preloader 闭源，随设备固件 |
| Qualcomm `qcom` / `qcom-edl` | 88 / 93 | `boot-assets` + Radxa 已覆盖 QCS6490/QCM6490/QCS9100/QCS9075；其余（QCS8550/SM8xxx 等）需各自 Firehose/FlatBuild（Qualcomm Artifactory 不公开） |
| Allwinner `allwinner-*` | 36 / 38 | `fel_miniloader` 只有 sun60iw2（A523/A733）的 `emmc-thunk` |
| Samsung `samsung-heimdall` | 36 / 36 | `sboot.bin` / PIT 闭源（Odin 固件） |
| TI `ti-am62x` | 22 / 32 | 只有 AM62x 全系；AM335x/AM437x/AM57x 需各自 SPL/u-boot（仓库无预编译） |
| HiSilicon `kirin` / `hisilicon` | 21 / 19 | 设备 fastboot 固件；`edk2-non-osi` 只有服务器 fip/bl1，不适用于手机流程 |
| NXP `nxp-uuu` | 20 / 20 | `meta-imx` 只有源码/recipe，无 `imx-boot` 预编译 |
| Unisoc `unisoc-spd-dump` | 20 / 21 | 只有 T117 FDL1；其余 FDL1/FDL2 随设备固件 |
| Amlogic `amlogic-pyamlboot` | 19 / 28 | `pyamlboot` 只有 7 板，现有 17 板覆盖 9 颗 SoC；其余需 BSP 构建 |
| Xiaomi `xiaomi` | 13 / 13 | 设备 `boot.img`/`vbmeta`（MIUI/HyperOS 固件） |
| NVIDIA `nvidia-tegra` | 6 / 7 | `edk-nvbin` 只有 T234（Orin NX）的 `uefi_jetson.bin`/`blob.bin`/`BOOTAA64.efi`；T194/T186/T124/T114/T30/T20 需各自 L4T BSP |
| Broadcom `raspberry-rpiboot` | 4 / 6 | `usbboot` 只有 BCM2712/BCM2711 gadget；BCM2710/2837/2836/2835 需对应 bootcode |
| SOPHGO `sophgo` | 4 / 10 | 只有 CV18xx 的 `fip.bin`/`boot.sd`；SG200x/SG2042/SG2044 需 BSP 构建 |
| ArtInChip `artinchip` | 6 / 6 | 仅 SDK 构建 |
| Amlogic STB `c905` | 3 / 3 | 设备固件 |
| Rockchip `rockchip` | 1 / 44 | RK3066：`rkbin` 当前树缺 `30_LPDDR2_300MHz_DDR3_300MHz_20130517.bin` / `rk30usbplug.bin` |
| SpacemiT `opirv2` | 1 / 2 | 只有 K1 的 FSBL/u-boot-opensbi；K1 Pro 需对应 BSP |
| D-Robotics `rdk` | 1 / 3 | S100 无 miniboot（X3/X5 已有） |

补充说明：

- **Arduino UNO Q (QRB2210)**：`qrb2210` 已加入目录，BL 来自 `armbian/qcombin` 的 `Agatti/arduino-uno-q/`（xbl/tz/abl/hyp/rpm/rawprogram/patch + `Agatti/prog_firehose_ddr.elf`）；`qcom` 默认 `allow_missing=true`，可先刷 BL 链，OS 的 `disk-sdcard.img.esp/root` 由 Arduino 官方镜像提供。
- **Qualcomm QCS9100 / QCS9075 / QCM6490**：`xbl` / `uefi` / `tz` / `prog_firehose_*.elf` 已从 Radxa AIRbox Q900、VMARC Q9075-IO、Dragon Q6A 的公开 `bootbinaries` 下载到 `qcom/boot/<soc>/`；UFS 的 `rawprogram*.xml` / `patch*.xml` / GPT 已用 `tools/qualcomm/ptool` 从 `partition_ufs.xml` 生成（QCS9100 0..4，QCM6490 0..5）。`qcom` 默认 `allow_missing=true`，缺 `efi/rootfs` 时只刷 BL 链。
- **QCS6490 Dragon Q6A**：`qcom/boot/dragon-q6a/` 是完整的 SPI-NOR flat build（含 `rawprogram0.xml`/`patch0.xml`），可直接烧 SPI NOR。
- `sftool` 是 **SiFli SF32LB52/55/56/57/58** 的工具（不是 Unisoc），带 ram_patch stub；如果要支持 SiFli，需要新增一个 `sifli` 插件。
- `bootloader-riscv / uboot-2022.10 / opensbi / buildroot / mfgtools / meta-imx` 都是**源码**，仓库里没有预编译 BL；需要交叉编译后才能生成。
- 给到固件后放进 `boot/<soc>/`，在 manifest 里把该型号 `bl` 改成 `true`，并在 `boot/README.md` 记录来源即可，无需改代码。

---

## 6. 排障

| 现象 | 检查 |
|---|---|
| 下拉里找不到型号 | 用筛选框搜 id（如 `3588`）；或在 manifest `socs` 里补一行 |
| 显示 `· 需 BL` | 该 SoC 没有内置 BootLoader，需放入 `boot/` |
| 扫描不到设备 | 是否进下载模式（BROM/EDL/Maskrom/FEL/RCM/DFU/USB Burn）；驱动是否装好 |
| `{token} is not set` | 该 SoC 的 `deviceDefaults` 缺字段；用 `--opt key=value` 显式补 |
| 找不到工具 | `tools/windows/<tool>.exe` 是否存在；或加入 `PATH` |
| 写入后不启动 | BL 是否与 SoC 匹配；检查 GPT/分区表 |
| 权限不足（Windows） | 以管理员运行（写 `\\.\PhysicalDriveN` 需要 UAC） |
