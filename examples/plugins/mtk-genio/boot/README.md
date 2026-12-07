# MTK boot materials (bundled)

Little Kernel (`lk.bin`) Download Agent for MediaTek boards, used by
`mtk-flash` to enter BROM → DA → Fastboot and flash eMMC/UFS.

| Path | Board | Note |
|------|-------|------|
| `x8390/lk.bin` | Radxa X8390 (MT8390 / Genio 700) | default target |
| `radxa-nio-12l/lk.bin` | Radxa NIO 12L (MT8395 / Genio 1200) | |

These are prebuilt binaries published by MediaTek / board vendors (no public
source). Source mirror: <https://github.com/wentywenty/mtkbin>.

The `libdram.a` / `libbase.a` static libraries from that repo are build inputs
for the ATF/TF-A boot stack (consumed by `armbian/build`) and are **not**
required at flash time, so they are not bundled here.

The `lk.bin` files here are only a fallback: `flasher.py` normally extracts
`lk.bin` / `fip.img` straight out of the Armbian image (matching the exact
build), and only falls back to these if extraction is unavailable.
