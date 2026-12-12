# NVIDIA Jetson Orin (Tegra234) RCM — native Windows port

Native Windows (`MSVC` + `libusb`) reimplementation of NVIDIA's closed-source
`tegrarcm_v2` for **Tegra234** (Jetson Orin, chip `0x23`).

The T234 RCM protocol was reverse-engineered from the official `tegrarcm_v2`
Linux ELF (see [`PROTOCOL.md`](PROTOCOL.md)) and cross-checked against the WendyOS
`wendy` CLI, which reimplemented the same protocol in Go and validated it on real
Orin/Thor hardware.

## Key finding: T234 has no RCM message framing

Unlike the classic `NVIDIA/tegrarcm` (T20/T30/T114/T124, and even T186/T194/T210),
the T234 bootrom reads each boot image as **raw bytes on the bulk OUT endpoint**.
There is no `rcm40_msg_t` header, no opcode, no CMAC/RSA envelope. See
[`PROTOCOL.md`](PROTOCOL.md) for the full wire format.

## Stage-1 RCM boot sequence (T234)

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

After the blob boots (UEFI + initrd), the device exposes USB mass-storage LUNs;
the host then writes the eMMC GPT + partitions (the imager's raw-disk writer).

## Status

**VERIFIED END-TO-END ON REAL HARDWARE** (Jetson Orin NX 16GB, `0955:7323`):

- `--uid` → `BR_CID: 0x80012344705E02C01800000007020040` (chip `0x23`), no timeout.
- `--new_session --uid --download bct_br/mb1/psc_bl1/bct_mb1` → all four sent, state 5.
- `--pollbl` → `BL: version 1.4.0.4-t234-54845784-e89ea9bc`, `last_boot_error: 0`.
- `--download bct_mem/blob` (81.8 MB) → sent, state 8; the device then re-enumerated
  and exposed its storage as a USB mass-storage LUN → RCM boot complete.

The decisive fix for the bulk download is end-of-transfer **ZLP** framing for
images whose length is an exact multiple of the 512-byte max packet size.

## Build

```
cl /nologo /O2 /std:c11 /D_CRT_SECURE_NO_WARNINGS /I. /I"<libusb>\include" \
   tegrarcm_v2.c \
   /link /OUT:tegrarcm_v2.exe "<libusb>\VS2022\MS64\dll\libusb-1.0.lib" ws2_32.lib
```

`libusb-1.0.dll` must sit next to `tegrarcm_v2.exe`.
