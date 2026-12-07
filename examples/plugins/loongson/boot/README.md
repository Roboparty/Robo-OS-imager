# 龙芯 Loongson (LoongArch)

LoongArch boards (2K/3A series) boot from **SD / SPI NOR / SSD**; there is no
vendor USB BROM flash tool. Flash = write the disk image to storage:

```bash
sudo dd if=loongson-*.img of=/dev/sdX bs=4M oflag=sync
```

- UEFI/PMON firmware lives on SPI NOR / the boot partition of the image.
- `image` = the robo-os / Loongnix `.img`.

Binary source: Loongnix / the board vendor's image download. (Placeholder until
a specific board + U-Boot/PMON flow is pinned.)
