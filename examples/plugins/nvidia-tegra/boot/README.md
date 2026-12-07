# NVIDIA Jetson Orin boot binaries (bundled)

The Jetson Orin boot loader lives in the module's **QSPI-NOR flash** as a
TianoCore EDK II UEFI firmware, which then loads an ARM64 UEFI launcher from
the boot partition.

## Present here (`jetson-orin-nx/`)

| File | Role |
|------|------|
| `BOOTAA64.efi` | L4TLauncher OS launcher, goes at `\EFI\BOOT\BOOTAA64.EFI` on the ESP (a.k.a. `boot64.efi`) — extracted from the robo-os Orin NX image ESP |
| `uefi_jetson.bin` | UEFI firmware programmed into the QSPI-NOR (the CPU boot loader) — from L4T r36 BSP |

## Stage-1 RCM (native reimplementation target)

The exact T234 sequence (`--chip 0x23`) is two `tegrarcm_v2` calls — see
`rcmboot_blob/rcmbootcmd.txt`:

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

The full `rcmboot_blob/` (incl. `blob.bin` 81 MB, the real `tegrarcm_v2`, and
the QSPI `generic/cfg/flash_t234_qspi*.xml` layouts) lives in the binary repo
**`wentywenty/edk-nvbin`** (`jetson-orin-nx/l4t36/`), not vendored here (blob too
big for this repo).

## Tool

`tegrarcm` (native MSVC build in `tools/windows/tegrarcm/`) covers Tegra20/30/
114/124. Orin (Tegra234) needs the clean-room `tegrarcm_v2` reimplementation
documented in `tools/windows/tegrarcm/README.md`.
