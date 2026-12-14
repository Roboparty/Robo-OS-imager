# Tegra234 NV3P ("Tegra3p") applet protocol

Reverse-engineered from NVIDIA's closed-source `tegradevflash_v2` (ELF32, **not
stripped**, full `.symtab`) shipped in `Linux_for_Tegra/bootloader/`.
Every claim below is backed by a symbol + disassembly of that binary.

This is the protocol our native `tegrarcm_v2.exe` must speak **after** the RCM
download of `blob.bin` finishes, in order to write partitions (eMMC / NVMe / SPI).

```
host                                 device
 |-- RCM: bct_br, mb1, psc_bl1, bct_mb1 (raw USB, no framing) ->|
 |-- RCM: pollbl, bct_mem, blob.bin    (raw USB)               ->|
 |                                        MB2 / UEFI + "applet" starts
 |<================ NV3P framing from here ====================>|
```

## 1. USB transport

`NvTegraParseUsb` (`0x804ea74`) selects the device purely by **VID = 0x0955**
(any PID). It then looks for an interface with:

```
bInterfaceClass    = 0xff
bInterfaceSubClass = 0xff
bInterfaceProtocol = 0xff
```

and requires **exactly two bulk endpoints** in that interface:

- `bEndpointAddress & 0x80 == 0` → bulk OUT
- `bEndpointAddress & 0x80 != 0` → bulk IN

`wMaxPacketSize == 0x200` (512) is recorded as "high speed". Transfers are
issued per 16 KiB (`0x4000`) USB bulk URBs (`NvTegraUsbWriteTimeout`,
`0x804f106`) — the same chunking our RCM code already uses.

## 2. Frame format

Little-endian, both directions.

```
offset size field
0      4    packet type      1=command 2=data 3=ACK 4=NAK 8=status 9=complete
4      4    code             ACK/NAK/status/complete carry their own code here
8      8    sequence         u64, incremented per frame
16     4    payload length   payload bytes    (omitted for type 3 / 4)
20     n    payload
20+n   4    checksum
```

- `checksum` is a **byte sum**, not a CRC (`NvTegraComputeChecksum`, `0x80502fb`):

  ```
  sum      = Σ bytes(header[0..16)) + Σ bytes(payload)
  checksum = (uint32_t)(-sum)                        ; written as plain u32
  ```

  The 4-byte length field is **not** part of the sum. The receiver checks that
  `Σ header + Σ payload + checksum == 0` (`NvTegra3pReceive`, `0x804ddc1`).
- Even ACK/NAK frames carry the 4-byte checksum (16 + 4 = 20 bytes on the wire).
- After a command/data frame the sender increments `seq`, then waits for the ACK
  (`NvTegra3pSend`, `0x804e015`). The ACK must echo `seq` (`0x804dc3a`).
- Host→device `type`: `1` = command, `2` = data, `3`/`4` = ACK/NAK sent while
  receiving a read (`NvTegra3pReceive` calls `NvTegra3pSend` with 3/4 at
  `0x804ddf5` / `0x804de49`).
- **Command opcodes live in the payload**, first u32 of a `type 1` frame
  (`NvTegra3pCommandSend` `0x804e1a4`: header type 1 + segments `{u32 opcode}`,
  `{payload}`), not in the header.

### 2.1 Device → host responses

| type | meaning |
|------|---------|
| 3 | ACK of the previous command/data frame (seq must match) |
| 4 | NAK, followed by 8 more payload bytes (two u32) |
| 8 | status / error: payload = `{u32 status, char text[]}` |
| 9 | completion: payload = 8 bytes `{u32 status_lo, u32 status_hi}` |

`NvTegraHandleStatus` (`0x804e0fb`) prints the text and answers a `type 8` frame
with a `type 1` command frame carrying opcode **9** and `{0,0}`
(`NvTegra3pCommandComplete`, `0x804e0aa`).

## 3. Command opcodes (payload[0] of a type-1 frame)

| op | symbol / use | payload | reply |
|----|--------------|---------|-------|
| 1  | "is cboot" (`NvTegraDevFlashIsCboot`, `0x80498fd`) | — | 8/9 |
| 3  | **write partition – open** (`NvTegraDevFlashWritePartition`, `0x804a176`) | `struct part_req` | 8 bytes `{u32, u32}` |
| 4  | **read partition – open** (`NvTegraDevFlashReadPartition`, `0x804a0a9`) | `struct part_req` | 8 bytes |
| 5  | **erase partition** (`NvTegraDevFlashErasePartition`, `0x8049da0`) | `struct part_req` | 8 bytes, then status |
| 6  | OEM command (`NvTegraRunOemCmd`, `0x804bbee`) | — | — |
| 7  | **reboot** (`NvTegraDevFlashReboot`, `0x8049c6f`) | `{u32 action}` 1=coldboot, 0=recovery | 8 bytes, expects `0x18` |
| 9  | command complete / ack of a type-8 status | `{u32, u32}` (0,0) | ACK |
| 0xb| set verify partition (`0x8049f8e`) | | |
| 0xc| verify partition (`0x8049eb8`) | | |
| 0xd| CCG firmware update (`0x804a359`) | | |

Data transfer uses `type 2` frames (`NvTegra3pDataSend`, `0x804e396`) with raw
bytes and no opcode.

### 3.1 `struct part_req` (64 bytes)

Built on the stack before opcode 3 / 5 (`NvTegraDevFlashWritePartition`,
`0x804a1af`…`0x804a2f2`):

```c
struct part_req {           /* 64 bytes, little endian */
    uint32_t device_type;   /* +0x00  see §3.2 */
    uint32_t instance;      /* +0x04  e.g. 0 for /spi/0 */
    uint32_t reserved0;     /* +0x08 */
    uint32_t reserved1;     /* +0x0c */
    uint64_t size;          /* +0x10  file size (0 for erase) */
    char     name[40];      /* +0x18  partition name, NUL padded */
};
```

Opcode 3 reply (8 bytes):
- `0` → accepted, no CRC
- `4` → accepted, **send a trailing CRC32** (see §3.3)
- anything else → error

Opcode 5 (erase) reply `0` → then read the completion with `GetCommandStatus`
(`0x804e298`).

### 3.2 Device type enum (`NvTegraPartitionParseDeviceType`, table @ `0x80cc780`)

| value | name |
|-------|------|
| 0 | `sdmmc_boot` |
| 1 | `sdmmc_user` |
| 2 | `snor` |
| 3 | `spi`  ← QSPI |
| 4 | `sata` |
| 6 | `sdcard` |
| 7 | `ufs` |
| 8 | `ufs_user` |
| 9 | `external` |
| 0xa | `rcm` |
| 0xc | `nvme` |

Partition paths are `/<device>/<instance>/<name>`, e.g. `/spi/0/BCT`
(`NvTegraParseDevicePath`, `0x8049a1b`; split on `/`, exactly 3 tokens).

### 3.3 Data phase (`NvTegra3pSendFile`, `0x804e76f`)

1. chunk = 1 MiB (`0x100000`), or the file size if smaller.
2. loop: `read(chunk)` → `type 2` frame → wait ACK.
3. if the device asked for CRC (`reply == 4`): keep a running
   `crc32` (`NvTegraUtilCrc32`, `0x8050cbc`) over all bytes and finish with one
   more `type 2` frame carrying the **4-byte CRC**.
4. finally `NvTegra3pGetCommandStatus` (`0x804e298`) reads the completion
   (type 9) or status (type 8) frame.

Erase (opcode 5) skips the data phase and goes straight to `GetCommandStatus`.

## 4. What `--qspi-only` actually does

`tegraflash.py` has no special "SPI" write opcode. It parses
`flash_t234_qspi.xml` and for every partition issues the same
`tegradevflash_v2 --write /spi/0/<name> <file>` / `--erase` calls used for eMMC
(`tegraflash_impl_t234.py`: `tegraflash_just_flash` → `tegradevflash --pt ... --create`).
The GPT itself is written as ordinary partitions named `gpt` / `secondary_gpt`.

So:

- No nv3p "create GPT" command to port.
- The QSPI layout comes from the XML; the image files are the usual signed ones
  (`BCT`, `A_mb1`, `A_psc_bl1`, `A_MB1_BCT`, `A_MEM_BCT`, `A_cpu-bootloader`,
  `A_uefi`, ...).

## 5. Open items (need hardware to confirm)

1. Which PID the running applet exposes and whether it keeps the same APX
   device node the RCM code left open.
2. Whether the length field is really excluded from the checksum on the wire
   (TX code says yes; RX check reads header + payload + trailer only).
3. Exact opcode-1 reply (`--is-cboot`).
4. Opcode 4 (read) reply layout — only needed for `--read` / sparse updates.

## 6. Reimplementation plan

Extend `tegrarcm_v2.c` with a small nv3p layer:

```
--write  /<dev>/<inst>/<name> <file>
--erase  /<dev>/<inst>/<name>
--reboot coldboot|recovery
--probe
```

The Orin plugin flow then becomes:

```
tegrarcm_v2 --chip 0x23 0 --pollbl --download bct_mem ... --download blob blob.bin
tegrarcm_v2 --write /spi/0/BCT bct.bin
tegrarcm_v2 --write /spi/0/A_mb1 ...
tegrarcm_v2 --reboot coldboot
```
