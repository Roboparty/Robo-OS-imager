# T234 (Jetson Orin) RCM protocol — reverse-engineered from `tegrarcm_v2`

This documents the T234 (Tegra234 / chip `0x23`) bootrom RCM USB protocol, reverse
engineered from NVIDIA's closed-source `tegrarcm_v2` Linux ELF (`mainT23x` /
`tegrarcm_core_t23x.c`) and cross-checked against the WendyOS `wendy` CLI
(`wendylabsinc/WendyOS`, package `tegraflash/rcm` + `tegraflash/bringup` + the
Windows `tegraflash/winusb` backend), which reimplemented this protocol in Go and
validated it on real Orin/Thor hardware.

## TL;DR — no RCM message framing

T234 is **fundamentally different** from the classic `NVIDIA/tegrarcm` protocol
(T20/T30/T114/T124, and even T186/T194/T210). There is **no `rcm40_msg_t` header,
no opcode, no CMAC/RSA signature envelope, no `RCM_MIN_MSG_LENGTH` padding**. The
bootrom reads each boot image as **raw bytes on the bulk OUT endpoint**. Wrapping
the payload in the old protocol envelope makes the bootrom reset silently.

The host-side RCM state is a 1-byte counter persisted in a file named
`rcm_state` in the current working directory (this is how the two-invocation
sequence in `rcmbootcmd.txt` carries state across process runs).

## USB device

| Field | Value |
|---|---|
| Vendor ID | `0x0955` |
| Product ID | `0x7<module>23` — low byte is the chip ID (`0x23` = T234), second nibble the module SKU (`0x73` = Orin NX 16GB, `0x70` = AGX Orin 32GB, `0x75` = Orin Nano 8GB, …) |
| Interface | 1 interface (class `0xff`, vendor-specific), 2 bulk endpoints |
| Bulk OUT | `0x01`, max packet 512 (high-speed) |
| Bulk IN | `0x81`, max packet 512 |

## Operations

### `--uid` — read chip ID (BR_CID / ECID)

A **control** transfer on EP0 (not bulk):

```
bmRequestType = 0x80  (IN | standard | device)
bRequest      = 0x06  (GET_DESCRIPTOR)
wValue        = 0x0303 (descriptor type 3 = STRING, index 3 = iSerialNumber)
wIndex        = 0x0000 (language ID 0)
wLength       = 0x82  (130 bytes)
```

The bootrom replies with a standard USB string descriptor:
`bLength`, `bDescriptorType=0x03`, then UTF-16LE code units. Each code unit's low
byte is one hex digit of the ECID, stored **reversed**. So decode = collect the
low bytes of each UTF-16LE code unit, then reverse the ASCII string. Example
(from real hardware):

```
raw UTF-16LE payload:  "04002070000000810C20E50744321008"
reversed (BR_CID):     "80012344705E02C01800000007020040"
                                        ^^  <- "23" = chip 0x23
```

This matches the official tool's `BR_CID: 0x80012344…` output format.

### `--new_session`

No USB traffic. Just reset the persisted `rcm_state` counter to `0`.

### `--download <name> <file>`

For each image, in state order: write the **raw file bytes** to bulk OUT, then
advance `rcm_state`. Two rules:

1. **Chunking**: split into ≤ 16 KiB (`0x4000`) chunks (a single huge bulk OUT
   write can fail / abort).
2. **ZLP framing**: if the total image length is an exact multiple of the endpoint
   max packet size (512), follow the final chunk with a **zero-length packet**
   (ZLP). The bootrom uses the ZLP as the end-of-transfer marker; without it, it
   keeps waiting and never ACKs the next image. `br_bct_BR.bct` is exactly
   8192 = 16×512 bytes, so it always needs the trailing ZLP.

No per-image ACK/status is read (a read here would just time out — and a
timed-out bulk-IN read is destructive on some platforms, aborting the endpoint).

### `--pollbl`

Read **68 bytes** from bulk IN. Layout:
- bytes `0..63` — mb1/bootloader version string (NUL-terminated).
- bytes `64..67` — `last_boot_error` (`uint32_t`).

The official tool prints `BL: version <str>` and ` last_boot_error: <n>`.

## Image table (order + state)

`--download <name>` values map to a fixed, ordered table. Each image has a
required RCM state (the "phase"); the download loop only sends an image when the
current state equals its phase.

| name | phase (state before send) | typical file |
|---|---|---|
| `bct_br`  | 1 | `br_bct_BR.bct` (BCT, "BCTB" magic, 8192 B) |
| `mb1`     | 2 | `mb1_t234_prod_aligned_sigheader.bin.encrypt` ("NVDA") |
| `psc_bl1` | 3 | `psc_bl1_t234_prod_aligned_sigheader.bin.encrypt` ("NVDA") |
| `bct_mb1` | 4 | `mb1_bct_MB1_sigheader.bct.encrypt` ("NVDA") |
| `bct_mem` | 6 | `mem_rcm_sigheader.bct.encrypt` ("NVDA") |
| `blob`    | 7 | `blob.bin` (mb2/UEFI/initrd payload) |

Validation done by the vendor tool (not required for the wire protocol): for
`mb1`/`psc_bl1`/`bct_mb1` it checks the file starts with the `"NVDA"` magic.

## State machine

Persisted in `rcm_state` (1 byte). Starting value is `0` when the file is absent.

```
0 --uid--> 1 --bct_br--> 2 --mb1--> 3 --psc_bl1--> 4 --bct_mb1--> 5
5 --pollbl--> 6 --bct_mem--> 7 --blob--> 8
```

The `rcmbootcmd.txt` sequence is two invocations:

```
tegrarcm_v2 --new_session --chip 0x23 0 --uid \
  --download bct_br  br_bct_BR.bct \
  --download mb1     mb1_t234_prod_aligned_sigheader.bin.encrypt \
  --download psc_bl1 psc_bl1_t234_prod_aligned_sigheader.bin.encrypt \
  --download bct_mb1 mb1_bct_MB1_sigheader.bct.encrypt

tegrarcm_v2 --chip 0x23 0 --pollbl \
  --download bct_mem mem_rcm_sigheader.bct.encrypt \
  --download blob    blob.bin
```

Command 1: state `0 → 5`. Command 2: state `5 → 8`. The `--pollbl` bulk-IN read in
command 2 is the "read the bct_mb1 response" step that completes the bootrom
handshake and keeps mb1 alive for `bct_mem`/`blob` (the WendyOS code does the same
read in-process as `readResponse` right after the bootROM image chain).

## Notes / gotchas

- The chip ID (`0x23`) is also encoded in the USB product ID (`0x7n23`), not only
  in the ECID.
- The vendor binary is a **32-bit x86 ELF** (`EM_386`, entry `0x08048308`), fully
  symbolicated but with DWARF debug info for libc only (the tegrarcm source is
  stripped of debug info; symbols + strings + disassembly were used).
- The T234 path lives in `tegrarcm_core_t23x.c` (`mainT23x`, `RcmDownLoadImages`,
  inlined `RcmWriteT23x`/`RcmReadT23x`/`RcmReadBl`/`NvTegraReadUidT23x`). The
  generic `NvTegraRcmCreateMsgFromBuffer`/`NvTegraRcmMapOpCode` dispatch returns
  error for chip `0x23` — T234 deliberately does **not** use the framed RCM path.

## Validation status

**VERIFIED END-TO-END ON REAL HARDWARE** (Jetson Orin NX 16GB, `0955:7323`):

- `--uid` (EP0 control read + ECID decode): returns
  `BR_CID: 0x80012344705E02C01800000007020040` (chip `0x23`), no timeout.
- `--new_session --uid --download bct_br/mb1/psc_bl1/bct_mb1`: all four images
  sent, `rcm_state` reaches 5.
- `--pollbl`: returns `BL: version 1.4.0.4-t234-54845784-e89ea9bc`,
  `last_boot_error: 0`.
- `--download bct_mem/blob` (81.8 MB): sent, `rcm_state` reaches 8, after which
  the device re-enumerated and exposed its storage as a USB mass-storage LUN
  (a `Generic STORAGE DEVICE`, ~29.7 GB, MBR, online) — i.e. the RCM boot
  completed.

Critical detail that made the bulk download work: end-of-transfer **ZLP**
framing for images whose length is an exact multiple of the 512-byte max packet
size (`br_bct_BR.bct` = 8192 = 16×512). Without it the bootrom never ACKs the
next image. The bootROM download loop also has to be live — a device left sitting
in RCM for a long time will NAK bulk OUT until re-entered (power-cycle) into RCM.
