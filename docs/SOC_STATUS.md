# SoC 支持状态（BL / 资源）

生成自 `examples/plugins/*/manifest.json` 的 `socs[].bl`。

状态：✅ 已内置 BL · ⚪ 缺 BL · ➖ 无需 BL（直接写盘）

## 真机验证记录

| 日期 | SoC | 板卡 | 镜像 / 内核 | 结果 |
|---|---|---|---|---|
| 2026-12-12 | MT8390 (x8390) | MediaTek Genio 700 EVK | Armbian 7.3.7-edge-genio | ✅ 启动成功 |
| 2026-12-12 | T234 (Orin NX 16GB) | Jetson Orin NX | T234 RCM 下载 + USB mass-storage 暴露 | ✅ |
| 2026-12-14 | T234 (Orin NX 16GB) | DM-ORIN NX 载板 | R39.2.1 flash blob（含 mb2_applet）+ nv3p | ⚠️ applet 不响应（NVIDIA 原版工具同样失败） |
| 2026-12-14 | QCS6490 | Rubik Pi 3（128 GB UFS 2.2） | QLI.1.4 Ubuntu 24.04（`qdl -s ufs`） | ✅ 启动到登录界面 |
| 2026-12-14 | QCS6490 | Rubik Pi 3 + `robo-os_26.11.0 ... _Rubikpi-3_...img` | 512 B 扇区 GPT 镜像写入 4K UFS | ❌ UEFI 停在 `UEFI End` / `alloc magic is broken`（镜像布局问题，非板卡故障；见 `docs/FLASHING.md`） |
| 2026-12-14 | QCS6490 | Rubik Pi 3 + `robo-os_26.11.0 ...` | `image_to_rawprogram` 按真实盘容量重建 4K GPT + 按分区写入 | ✅ 启动到 `root@rubikpi-3`（`robo-os 26.11.0-trunk-2.0.5 noble` / 内核 `7.3.1-edge-qcs6490` / root 密码 `robo`），需最小 `grub.cfg` + 模块黑名单，详见 `docs/FLASHING.md` |
| 2026-12-14 | QCS6490 | Rubik Pi 3 + `robo-os_27.02.0-trunk-2.0.5_Rubikpi-3_noble_edge_7.3.1_xfce_desktop.img`（sha256 `5e922f1e…`） | `image_to_rawprogram --trim-tail --split-out` + 最小 `grub.cfg` + 去掉 `/boot/efi` 的 `fstab` + LUN1–6 + patch1–6（已产品化为 qcom 插件 `imageprep`，`0435c9b`） | ✅ 稳定运行：`systemd is-system-running=running`、0 failed units、自动 root 登录、uptime 5 min+ |
| 2026-12-18 | RK3588S | Orange Pi 5 Plus（8 GiB LPDDR4X 2112MHz，eMMC） | `robo-os_27.02.0-trunk-2.0.5_Orangepi5-plus_noble_current_6.18.67_xfce_desktop.img`（sha256 `b3eb935d…`） | ✅ Windows + Rockchip 官方 `rockusb.sys` 驱动 + 原生 `rkflash.exe`（`tools/windows/rockusb/`）整盘 `wl 0`（100%，约 24 MB/s）；复位后串口显示 DDR 初始化 → `U-Boot SPL 2026.01` → `BL31 v2.13.0` → U-Boot → `boot.scr` → 加载内核 `Starting kernel ...` |

### Rubik Pi 3 存储定性

板上**有两块存储**，别混：

| 设备 | 型号 | 容量 | 接口 | 用途 |
|---|---|---|---|---|
| `sda`（LUN0）| SK hynix **H9QT0G6CN6X146** uMCP | 128 GB（UFS 2.2）+ 8 GB LPDDR4X | `ufshcd-qcom 1d84000.ufs` | 厂商默认启动盘 |
| `nvme0n1` | **Great Wall GW3500 256GB**（MAXIO MAP1202） | 256 GB | PCIe `0001:01:00.0` | M.2 2280 扩展位 |

板上实测（`lsblk` + `lspci`，Ubuntu 24.04）：

```
sda      114.4G disk  H9QT0G6CN6X146     (sda1 /boot/efi, sda2 /var/persist, sda3 /)
sdb..sdh         各 LUN（20M ~ 2.5G）
nvme0n1  238.5G disk  TRAN=nvme  Great Wall GW3500 256GB
         0001:01:00.0 Non-Volatile memory controller: MAXIO MAP1202 (DRAM-less)
```

- XBL：`Boot Device: UFS`、`UFS INQUIRY ID: SKhynix H9QT0G6CN6X146 A003`、
  `UFS Boot LUN: 1`（Gear/LUN 是 UFS 专有字段，NVMe 不会报）。
- UFS 逻辑扇区 **4096 B**、7 个 LUN（`rawprogram0..6`）；UFS 在 Linux 里以 SCSI 盘出现。
- 所以：**启动盘是 UFS；"PCIe 存储"是 M.2 上的 NVMe**，二者独立。
  512 字节扇区的发行版镜像（如 `robo-os_*_Rubikpi-3_*.img`）天然适合写 NVMe，
  写 UFS 必须先按 4K 重建 GPT（见 `docs/FLASHING.md`）。

### Rubik Pi 3 间歇性复位（systemd 阶段）

现象：systemd 启动到 ~13–16 s 硬复位（无 panic、无 `systemd-shutdown`，PBL 从零重来），
而 `init=/bin/bash`（纯内核）能长时间稳定。

**已定位的证据（均为真机日志）**：

- 复位不由内核 panic 引起；下一次 XBL 日志出现 `PM: xVdd reset` + `PM: PON by PWR key DEB`，
  即 **PMIC 侧看到供电轨塌陷**，不是 SoC 侧 `PSHOLD` 异常。
- 崩溃点**与具体服务无关**：每次复位的最后一条 systemd 消息都不同
  （`hpm-sreset` / `run-rpc_pipefs` / `NetworkManager-dispatcher` / `armbian-hardware-optimize` / `udisks2`），
  说明是**时间/负载相关**而非某驱动 probe。
- Linux 侧**没有任何供电管理驱动**：`/sys/class/power_supply/` 为空，SPMI 下只绑了 `pon`/`rtc`，
  `pmic-glink` 还是 `deferred probe pending: failed to initialize pdr`。
  XBL 每次也报 `PM: PM_DT_PARSING_ERR: charger`、`usb: chgr - SDP_CHARGER`。
  → 输入限流/充电器策略始终是 PMIC 默认值，没有被软件配置过。
- 排除项（都在 `init=/bin/bash` 里实测稳定）：
  - 单核跑满 CPU 20 s → `LOAD_SURVIVED_20S`
  - UFS 连续写 300 MB（592 MB/s, fsync）→ 正常
  - 读 `/dev/hwrng` 64 B（QCOM RNG/crypto）→ 正常
  - 手动 `udevadm trigger --action=add`（无 udevd）→ 正常
  - `robopi-seven-capture`（CAN + 采集）→ 正常
  - `modprobe brcmfmac`（AP6256 / BCM43456 SDIO）→ 正常
- 把 RoboParty 全部服务（`hpm-*`/`usbcan-capture`/`robopi-*`/`rp-*`/`hpm-autoflash`）+
  `NetworkManager`/`bluetooth`/`armbian-zram-config`/`armbian-hardware-optimize`/
  `lttng-sessiond`/`udisks2` 共 17 个单元 `mask` 后，从 bash `exec systemd` **仍然立刻塌**，
  且连一条 `systemd[1]:` 都没打印出来 → 崩溃发生在 systemd 极早期。
- `systemd.mask=systemd-udev-trigger.service` 启动可稳定（但缺 `/dev/disk/by-label/*`，
  会挂 90 s 进 degraded、无串口 getty）。

**结论（2026-12-14 晚更新，已跑通稳定启动）**：
- 用 **27.02.0 镜像**（`robo-os_27.02.0-trunk-2.0.5_Rubikpi-3_noble_edge_7.3.1_xfce_desktop.img`，
  sha256 `5e922f1e…`）全量刷写 + 我们那套最小 `grub.cfg` / 去掉 `/boot/efi` 的 `fstab`
  之后，板子可以稳定跑起来：`systemctl is-system-running = running`、failed units = 0、
  自动 root 登录、`uptime` 连续 5 分钟以上。**26.11.0 镜像上的 PSHOLD/xVdd 复位在 27.02.0 上没再复现**。
- 27.02.0 的 rootfs 分区尾部不在 4K 边界（518 B LBA 28860382），用
  `image_to_rawprogram.py --trim-tail` 向下取整丢掉 3584 B 尾零头（ext4 按 4K 块分配，不受影响）。
- 启动后的实测：
  - DT 里**没有** `typec@1500` / `usb-vbus-regulator@1100`（`dtb_con` 的 DTBO overlay
    在 UEFI 侧走 `OsConfigTableSelection` → `Dtb apply overlay skipped`，没生效；
    裸 DTBO、ext4 内嵌 DTBO、`fdtoverlay` 合进 `dtb_a` 三种方式都试过：
    前两种被跳过，合进 `dtb_a` 后 UEFI 在下一步堆崩
    `alloc magic is broken at 0x27ecb8520: 6572760036397032`，需全量重刷才能恢复）
  - `/sys/class/power_supply/` 有 `qcom-battmgr-bat/usb/wls`（pmic-glink），但属性读值全是
    `Resource temporarily unavailable` —— 因为 ADSP 的 `qcom_q6v5_pas` 在黑名单里，
    pmic_glink 没法和 ADSP 通信。
  - 因此**充电输入限流这条链路仍未被软件接管**（XBL 仍打印 `PM_DT_PARSING_ERR: charger`、
    `usb: chgr - SDP_CHARGER`），但系统目前已经能稳定运行。

**下一步**：
1. 构建侧（`Roboparty/roboparty_build`，`d50303bf2 "update uefi board"` 已推）：
   - `config/boards/rubikpi-3.conf` 新增 `GRUB_WITH_DTB_DEPLOY="no"` + `extensions/grub-with-dtb.sh`
     增加该开关（不部署 `/boot/armbian-dtb-*`，`grub.cfg` 不再出 `devicetree`，绕开 EDK2 堆崩）；
   - `packages/bsp/rubikpi-3/patch-vendor-dtb.sh`（+ `a-overlay.dtso`）：把 `pm7250b` 的
     `typec@1500` / `usb-vbus-regulator@1100` 与 `regulator-vph-pwr` 合进 `dtb.bin`（`dtb_a` 分区）；
   - `patch/kernel/archive/qcs6490-7.3/0119-...-enable-typec-vbus.patch`：内核自带的
     `qcs6490-thundercomm-rubikpi3.dts` 使能 `&pm7250b_typec` / `&pm7250b_vbus`（备用；GRUB 不用内核 DTB 时用不到）；
   - `packages/bsp/rubikpi-3/build-dtso-img.sh` + `rubikpi.dtso`：构建 `rubikpi_dtso.img`（`dtb_con` overlay，
     但本 UEFI 会跳过它，见上）。
   - **待验证**：用上述改动重新构建镜像 + 刷入打补丁的 `dtb.bin`（`dtb_a`）后，从干净全量刷写启动，
     确认 `ls /sys/class/typec` 出现 `typec@1500`、`/sys/class/power_supply/qcom-battmgr-usb/input_current_limit`
     可读（当前尚未在板上确认；之前合进 `dtb_a` 的实验是在 UEFI 已崩坏的持久状态上做的，不能说明补丁本身有问题）。
2. 把 `qcom_q6v5_pas` 从黑名单里去掉（其余保留），看 ADSP 起来后 `qcom-battmgr-*`
   属性是否可读、输入限流是否被设置——这是让充电管理生效最省事的路径。
3. 若 `dtb_con` 可用：确认 `OsConfigTableSelection` UEFI 变量/配置来源，让 UEFI 真正应用 overlay。

**工具位置**
- 一键刷 27.02.0 这类整盘镜像：`qcom` 插件内置 `examples/plugins/qcom/imageprep.py`（commit `0435c9b`），
  `--cli run --provider qcom --mode flash --image <img> --opt directory=<FlatBuild>` 自动完成
  4K GPT、裁尾、拆分区、`grub.cfg`/`fstab` 补丁，再 `qdl` 一次写完（用法见 `docs/FLASHING.md`）。

## 总览

| 厂商 | SoC 数 | ✅ 已内置 BL | ⚪ 缺 BL | ➖ 无需 BL |
|---|---:|---:|---:|---:|
| Qualcomm | 93 | 5 | 88 | 0 |
| MediaTek | 62 | 2 | 60 | 0 |
| Rockchip | 44 | 43 | 1 | 0 |
| Allwinner | 38 | 2 | 36 | 0 |
| Samsung | 36 | 0 | 36 | 0 |
| TI | 32 | 10 | 22 | 0 |
| Amlogic | 28 | 9 | 19 | 0 |
| HiSilicon (Kirin) | 21 | 0 | 21 | 0 |
| Unisoc | 21 | 1 | 20 | 0 |
| NXP | 20 | 0 | 20 | 0 |
| HiSilicon | 19 | 0 | 19 | 0 |
| SOPHGO | 10 | 6 | 4 | 0 |
| Loongson | 7 | 7 | 0 | 7 |
| NVIDIA | 7 | 1 | 6 | 0 |
| ArtInChip | 6 | 0 | 6 | 0 |
| Ascend | 6 | 6 | 0 | 6 |
| Broadcom (Raspberry Pi) | 6 | 2 | 4 | 0 |
| Amlogic (STB) | 3 | 0 | 3 | 0 |
| D-Robotics | 3 | 2 | 1 | 0 |
| CIX | 2 | 2 | 0 | 0 |
| SpacemiT | 2 | 1 | 1 | 0 |
| Generic | 1 | 1 | 0 | 0 |
| **合计（去重）** | **467** | **100** | **367** | **13** |

## 各厂商明细

### Qualcomm
- 工具/插件：`qcom`, `qcom-edl`, `xiaomi`
- 总数 **93** · ✅ **5** · ⚪ **88** · ➖ **0**
- ✅ 已内置：`qcm6490`、`qcs6490`、`qcs9075`、`qcs9100`、`qrb2210`
- ⚪ 缺 BL：`msm8909`、`msm8916`、`msm8920`、`msm8937`、`msm8940`、`msm8952`、`msm8953`、`msm8976`、`msm8992`、`msm8994`、`msm8996`、`msm8998`、`qcm2290`、`qcm4290`、`qcm4325`、`qcm4490`、`qcm5430`、`qcm8550`、`qcs2290`、`qcs4290`、`qcs5430`、`qcs615`、`qcs8250`、`qcs8275`、`qcs8300`、`qcs8550`、`qrb4210`、`qrb5165`、`sc8280xp`、`sdm429`、`sdm439`、`sdm450`、`sdm460`、`sdm480`、`sdm630`、`sdm632`、`sdm636`、`sdm660`、`sdm662`、`sdm665`、`sdm670`、`sdm675`、`sdm678`、`sdm690`、`sdm695`、`sdm710`、`sdm712`、`sdm730`、`sdm730g`、`sdm750g`、`sdm765`、`sdm765g`、`sdm778g`、`sdm780g`、`sdm845`、`sdm850`、`sdm855`、`sdm860`、`sdm865`、`sdm870`、`sdm888`、`sm4250`、`sm4350`、`sm6115`、`sm6125`、`sm6225`、`sm6250`、`sm6350`、`sm6375`、`sm6450`、`sm7125`、`sm7150`、`sm7225`、`sm7250`、`sm7325`、`sm7350`、`sm7450`、`sm7475`、`sm7550`、`sm7635`、`sm8150`、`sm8250`、`sm8350`、`sm8450`、`sm8475`、`sm8550`、`sm8650`、`sm8750`

### MediaTek
- 工具/插件：`mtk`, `mtk-genio`, `xiaomi`
- 总数 **62** · ✅ **2** · ⚪ **60** · ➖ **0**
- ✅ 已内置：`mt8390`、`mt8395`
- ⚪ 缺 BL：`mt6580`、`mt6582`、`mt6592`、`mt6735`、`mt6737`、`mt6739`、`mt6750`、`mt6752`、`mt6753`、`mt6755`、`mt6757`、`mt6761`、`mt6762`、`mt6763`、`mt6765`、`mt6768`、`mt6771`、`mt6779`、`mt6781`、`mt6785`、`mt6789`、`mt6795`、`mt6797`、`mt6799`、`mt6833`、`mt6835`、`mt6853`、`mt6855`、`mt6873`、`mt6877`、`mt6879`、`mt6880`、`mt6883`、`mt6885`、`mt6886`、`mt6889`、`mt6891`、`mt6893`、`mt6895`、`mt6983`、`mt6985`、`mt6989`、`mt8163`、`mt8167`、`mt8168`、`mt8173`、`mt8176`、`mt8183`、`mt8186`、`mt8188`、`mt8192`、`mt8195`、`mt8365`、`mt8385`、`mt8666`、`mt8675`、`mt8678`、`mt8788`、`mt8791`、`mt8797`

### Rockchip
- 工具/插件：`rockchip`
- 真机验证：**rk3588**（Orange Pi 5 Plus）整盘 `robo-os_27.02.0 ... _Orangepi5-plus_...img` 已由 `rockusb.sys` + 原生 `rkflash.exe` 写入 eMMC 并启动（2026-12-18）；Windows 必须用官方 Rockusb 驱动，WinUSB 下 `0x0471/0x0472` 会超时。
- 总数 **44** · ✅ **43** · ⚪ **1** · ➖ **0**
- ✅ 已内置：`px3`、`px30`、`px5`、`rk1806`、`rk1808`、`rk1820`、`rk3032`、`rk3036`、`rk3126`、`rk3128`、`rk3128x`、`rk3188`、`rk3228`、`rk3229`、`rk322xh`、`rk3288`、`rk3308`、`rk3326`、`rk3328`、`rk3358`、`rk3366`、`rk3368`、`rk3368h`、`rk3399`、`rk3399pro`、`rk3506`、`rk3528`、`rk3538`、`rk3562`、`rk3566`、`rk3568`、`rk3572`、`rk3576`、`rk3582`、`rk3583`、`rk3588`、`rk3588s`、`rv1103`、`rv1103b`、`rv1106`、`rv1108`、`rv1126`、`rv1126b`
- ⚪ 缺 BL：`rk3066`

### Allwinner
- 工具/插件：`allwinner-sunxi-fel`, `allwinner-xfel`
- 总数 **38** · ✅ **2** · ⚪ **36** · ➖ **0**
- ✅ 已内置：`a523`、`a733`
- ⚪ 缺 BL：`a10`、`a100`、`a13`、`a133`、`a20`、`a23`、`a31`、`a33`、`a40i`、`a50`、`a527`、`a537`、`a63`、`a64`、`a80`、`a83t`、`d1`、`h2plus`、`h3`、`h5`、`h6`、`h616`、`h618`、`h700`、`h713`、`h728`、`r328`、`r329`、`r40`、`r528`、`r818`、`t3`、`t507`、`t509`、`t527`、`t536`

### Samsung
- 工具/插件：`samsung-heimdall`
- 总数 **36** · ✅ **0** · ⚪ **36** · ➖ **0**
- ⚪ 缺 BL：`exynos1280`、`exynos1330`、`exynos1380`、`exynos1480`、`exynos2100`、`exynos2200`、`exynos2400`、`exynos3110`、`exynos4210`、`exynos4212`、`exynos4412`、`exynos5250`、`exynos5260`、`exynos5410`、`exynos5420`、`exynos5422`、`exynos5433`、`exynos7270`、`exynos7420`、`exynos7570`、`exynos7580`、`exynos7870`、`exynos7880`、`exynos7885`、`exynos7904`、`exynos850`、`exynos8890`、`exynos8895`、`exynos9110`、`exynos960`、`exynos9610`、`exynos980`、`exynos9810`、`exynos9820`、`exynos9830`、`exynos990`

### TI
- 工具/插件：`ti-am62x`
- 总数 **32** · ✅ **10** · ⚪ **22** · ➖ **0**
- ✅ 已内置：`am6231`、`am6232`、`am6234`、`am6251`、`am6252`、`am6254`、`am6255`、`am62a3`、`am62a7`、`am62x`
- ⚪ 缺 BL：`am3352`、`am3354`、`am3356`、`am3358`、`am3359`、`am4372`、`am4376`、`am4378`、`am4379`、`am5718`、`am5728`、`am5748`、`am6411`、`am6412`、`am6421`、`am6422`、`am6441`、`am6442`、`am6526`、`am6528`、`am6546`、`am6548`

### Amlogic
- 工具/插件：`amlogic-pyamlboot`
- 总数 **28** · ✅ **9** · ⚪ **19** · ➖ **0**
- ✅ 已内置：`a311d`、`s805x`、`s905d`、`s905d3`、`s905x`、`s905x2`、`s905x3`、`s912`、`s922x`
- ⚪ 缺 BL：`a311d2`、`c302x`、`c308l`、`c308x`、`s805`、`s805y`、`s812`、`s905`、`s905l`、`s905w`、`s905w2`、`s905x4`、`s905x5`、`s905y2`、`s905y4`、`t962`、`t962e`、`t972`、`t982`

### HiSilicon (Kirin)
- 工具/插件：`kirin`
- 总数 **21** · ✅ **0** · ⚪ **21** · ➖ **0**
- ⚪ 缺 BL：`kirin620`、`kirin650`、`kirin655`、`kirin658`、`kirin659`、`kirin710`、`kirin810`、`kirin820`、`kirin9000`、`kirin9000e`、`kirin9000s`、`kirin9010`、`kirin930`、`kirin935`、`kirin950`、`kirin955`、`kirin960`、`kirin970`、`kirin980`、`kirin985`、`kirin990`

### Unisoc
- 工具/插件：`unisoc-spd-dump`
- 总数 **21** · ✅ **1** · ⚪ **20** · ➖ **0**
- ✅ 已内置：`t117`
- ⚪ 缺 BL：`sc7731e`、`sc9820e`、`sc9832a`、`sc9832e`、`sc9863a`、`t107`、`t310`、`t312`、`t606`、`t610`、`t612`、`t616`、`t618`、`t760`、`t765`、`t770`、`t820`、`ums512`、`ums9230`、`ums9230e`

### NXP
- 工具/插件：`nxp-uuu`
- 总数 **20** · ✅ **0** · ⚪ **20** · ➖ **0**
- ⚪ 缺 BL：`imx6dl`、`imx6q`、`imx6s`、`imx6sl`、`imx6sx`、`imx6ul`、`imx6ull`、`imx7d`、`imx7s`、`imx8dxl`、`imx8m`、`imx8mm`、`imx8mn`、`imx8mp`、`imx8qm`、`imx8qxp`、`imx8ulp`、`imx8x`、`imx93`、`imx95`

### HiSilicon
- 工具/插件：`hisilicon`
- 总数 **19** · ✅ **0** · ⚪ **19** · ➖ **0**
- ⚪ 缺 BL：`hi3516`、`hi3519`、`hi3559`、`hi3630`、`hi3635`、`hi3650`、`hi3660`、`hi3670`、`hi3716`、`hi3719`、`hi3751`、`hi3798`、`hi3798cv200`、`hi3798m`、`hi6210sft`、`hi6220`、`hi6250`、`hi6620`、`hi6920`

### SOPHGO
- 工具/插件：`sophgo`
- 总数 **10** · ✅ **6** · ⚪ **4** · ➖ **0**
- ✅ 已内置：`cv1800b`、`cv1801b`、`cv1810`、`cv1811c`、`cv1812h`、`cv1813h`
- ⚪ 缺 BL：`sg2000`、`sg2002`、`sg2042`、`sg2044`

### Loongson
- 工具/插件：`loongson`
- 总数 **7** · ✅ **7** · ⚪ **0** · ➖ **7**
- ✅ 已内置：`1a`、`2k0300`、`2k0500`、`2k1000`、`3a5000`、`3a6000`、`3c5000`
- ➖ 无需 BL（直接写盘）：`1a`、`2k0300`、`2k0500`、`2k1000`、`3a5000`、`3a6000`、`3c5000`

### NVIDIA
- 工具/插件：`nvidia-tegra`
- 总数 **7** · ✅ **1** · ⚪ **6** · ➖ **0**
- ✅ 已内置：`t234`
- ⚪ 缺 BL：`t114`、`t124`、`t186`、`t194`、`t20`、`t30`

### ArtInChip
- 工具/插件：`artinchip`
- 总数 **6** · ✅ **0** · ⚪ **6** · ➖ **0**
- ⚪ 缺 BL：`d133`、`d211`、`d213`、`d21x`、`d223`、`g102`

### Ascend
- 工具/插件：`ascend`
- 总数 **6** · ✅ **6** · ⚪ **0** · ➖ **6**
- ✅ 已内置：`310`、`310b`、`310p`、`610`、`910`、`910b`
- ➖ 无需 BL（直接写盘）：`310`、`310b`、`310p`、`610`、`910`、`910b`

### Broadcom (Raspberry Pi)
- 工具/插件：`raspberry-rpiboot`
- 总数 **6** · ✅ **2** · ⚪ **4** · ➖ **0**
- ✅ 已内置：`bcm2711`、`bcm2712`
- ⚪ 缺 BL：`bcm2710`、`bcm2835`、`bcm2836`、`bcm2837`

### Amlogic (STB)
- 工具/插件：`c905`
- 总数 **3** · ✅ **0** · ⚪ **3** · ➖ **0**
- ⚪ 缺 BL：`c905`、`c908`、`c908x`

### D-Robotics
- 工具/插件：`rdk`
- 总数 **3** · ✅ **2** · ⚪ **1** · ➖ **0**
- ✅ 已内置：`x3`、`x5`
- ⚪ 缺 BL：`s100`

### CIX
- 工具/插件：`cix`
- 总数 **2** · ✅ **2** · ⚪ **0** · ➖ **0**
- ✅ 已内置：`cd8160`、`cd8180`

### SpacemiT
- 工具/插件：`opirv2`
- 总数 **2** · ✅ **1** · ⚪ **1** · ➖ **0**
- ✅ 已内置：`k1`
- ⚪ 缺 BL：`k1pro`

### Generic
- 工具/插件：`generic-bmaptool`, `generic-command`, `generic-dfu`, `generic-fastboot`, `generic-flashrom`, `generic-snagboot`
- 总数 **1** · ✅ **1** · ⚪ **0** · ➖ **0**
- ✅ 已内置：`generic`

## 关键说明

- **Rockchip**：43/44 已内置合并好的 `LDR` loader；仅 `rk3066` 缺 `rkbin` 里的 RK30 组件。`rk1806` 是旧 `BOOT` 头，CRC 已校验。
- **Qualcomm**：QCS6490（Rubik Pi 3 / Dragon Q6A）、QCM6490、QCS9100、QCS9075（AIRbox Q900 / VMARC Q9075-IO）、QRB2210（Arduino UNO Q）已内置；QCS9100/QCM6490 的 `rawprogram/patch/GPT` 已用 `tools/qualcomm/ptool` 生成。QCS8550/SM8xxx 等没有公开 bootbinaries。
- **MediaTek**：只有 MT8390（x8390）和 MT8395（radxa-nio-12l）有 DA；其余需要厂商 preloader/DA。
- **Allwinner**：只有 A523/A733（sun60iw2）的 `emmc-thunk`。
- **Amlogic**：9 颗 SoC 有对应 u-boot；其余 19 颗需要 BSP 构建。
- **TI**：AM62x 全系有 SPL/u-boot；AM335x/AM437x/AM57x 没有预编译。
- **NXP**：`meta-imx` 只有源码/recipe，没有 `imx-boot` 预编译。
- **Unisoc**：只有 T117 的 FDL1；FDL2 随设备固件。
- **NVIDIA**：只有 T234（Orin NX）的 `uefi_jetson.bin`/`blob.bin`/`BOOTAA64.efi`；T194/T186/T124/T114/T30/T20 需要 L4T BSP。
- **Raspberry**：BCM2712（内置 gadget）和 BCM2711（`msd/`）可用；BCM2710/2837/2836/2835 需要对应 bootcode。
- **SOPHGO**：CV18xx（Duo）有 `fip.bin`/`boot.sd`；SG200x/SG2042/SG2044 需要 BSP 构建。
- **Samsung / Xiaomi / Kirin / HiSilicon / ArtInChip / C905**：没有可公开分发的 BL，需要设备固件/SDK。
- **Loongson / Ascend**：直接写 `.img`，不需要 BL。

