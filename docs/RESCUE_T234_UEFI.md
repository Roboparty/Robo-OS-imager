# T234（Orin）卡在 UEFI Shell 的救援步骤

适用现象：

- 上电只停在 `UEFI Interactive Shell v2.2`，串口出现
  `L4TLauncher: Attempting Recovery Boot`、
  `ReadAndroidStyleKernelPartition: Unable to located partition`、
  `Failed to boot recovery:0 partition`；
- 板子**没有砖**：RCM 正常、QSPI 里的 UEFI 正常、NVMe 根文件系统完好。

## 原因

1. **ESP（`FS2:`，NVMe 第 1 分区）缺少 `/boot`**
   L4TLauncher 只从启动分区读 `boot\extlinux\extlinux.conf` 及其中引用的
   Kernel/Initrd/DTB。ESP 里可能只有 `EFI\BOOT\BOOTAA64.efi`，
   于是 launcher 找不到内核，退到 recovery/网络启动。
2. **`RootfsStatusSlotA` 变量无效**（典型值 `0xFF000000`：magic 不是 `0xFACE`、
   retry count A = 0）→ UEFI 判定 rootfs 不可启动，强制 recovery。

变量编码（`Silicon/NVIDIA/Application/L4TLauncher/L4TRootfsValidation.h`）：

```
bit 0..15  magic   = 0xFACE
bit 16..17 current slot
bit 18..19 retry B
bit 20..21 retry A
```

可变启动（A 链、retry A=3）的合法值：**`0x0030FACE`**。

## 救援步骤

UEFI 启动时按 **`s`** 进入 Shell。

### 1. 检查 ESP 与 rootfs

```
map -r
fs2:
ls            # 期望有 EFI；没有 boot 就需要下面的拷贝
fs3:
ls boot       # 根文件系统的 /boot（Image、initrd、dtb、extlinux）
```

### 2. 把引导文件复制到 ESP（ESP 缺 `/boot` 时）

```
fs2:
mkdir boot
mkdir boot\extlinux
mkdir boot\dtb
mkdir boot\dtb\nvidia
cp fs3:\boot\extlinux\extlinux.conf fs2:\boot\extlinux\extlinux.conf
cp fs3:\boot\vmlinuz-<ver>            fs2:\boot\Image
cp fs3:\boot\initrd.img-<ver>         fs2:\boot\initrd.img
cp fs3:\boot\dtb\nvidia\<dtb>         fs2:\boot\dtb\nvidia\<dtb>
```

（`<ver>`/`<dtb>` 按 `extlinux.conf` 里的 `LINUX` / `INITRD` / `FDT` 取值。）

### 3. 复位 rootfs 状态

```
setvar RootfsStatusSlotA -guid 781E084C-A330-417C-B678-38E696380CB9 =CEFA3000
dmpstore -guid 781E084C-A330-417C-B678-38E696380CB9 RootfsStatusSlotA
```

期望输出 `CE FA 30 00`。然后：

```
reset
```

### 4. 验证

串口应出现内核日志并最终到达：

```
jetson-orin-nx login: root (automatic login)
root@jetson-orin-nx:~#
```

## 备注

- `setvar` 的十六进制值必须写成**一个连续串**（`=CEFA3000`），空格分隔会被拒绝。
- 复制到 ESP 的文件是持久的（FAT 分区）；修好后不要再删 `/boot`。
- 实测该 UEFI 在正常启动后不会递减 retry 计数；若以后再次进入 recovery，
  重复第 3 步即可。
- efivarfs 在本机内核不可用（`mount -t efivarfs` 返回 `Operation not supported`），
  因此系统内部无法自动复位该变量，只能通过 UEFI Shell 操作。
