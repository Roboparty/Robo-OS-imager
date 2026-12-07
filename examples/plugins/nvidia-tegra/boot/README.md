# NVIDIA boot binaries (bundled)

The NVIDIA target boots UEFI from NOR flash. The mandatory "binary part" is:

| File | Purpose |
|------|---------|
| `boot64.efi` | ARM64 UEFI boot application (boot manager / OS loader) |
| UEFI NOR flash image | the bootloader/firmware image programmed into the on-board SPI NOR |

## Status

`boot64.efi` and the UEFI NOR flash image are **not yet vendored here** — the
exact board/SKU determines which UEFI firmware and NOR image are needed. Drop
them into this directory to make the plugin self-contained (tool + binary).

The flashing tool (`tegrarcm` RCM recovery, or a SPI-NOR programmer for the
UEFI image) is declared in the plugin manifest.
