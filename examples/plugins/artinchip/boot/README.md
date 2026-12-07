# 匠芯创 ArtInChip

ArtInChip (广东匠芯创) RISC-V SoCs (D12x / D13x / G73x / D21x). Flash tools:

- **AiBurn** (single-device, USB/serial, GUI + CLI) — Windows.
- **AiBurnPro** (1-to-8 production) — Windows.
- **aicupg** (Luban-Lite SDK / VSCode task / CLI) — Linux/Windows.

Enter flash mode: blank chip boots to USB download; or hold BOOT pin; or run
`aicupg usb 0` in U-Boot / `aicupg` in Linux.

Binary source: the SDK firmware image (e.g. `D12x_demo68-nor_v1.0.0.img`) from
the Luban-Lite SDK (`gitee.com/artinchip/luban-lite`). Tools:
`gitee.com/artinchip/tools`.
