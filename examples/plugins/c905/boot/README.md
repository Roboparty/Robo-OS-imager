# C905

Placeholder plugin for the **C905** target. Default flow is fastboot
(`fastboot flash <partition> <image>`), falling back to a plain disk write if the
SoC has no fastboot.

`SCAFFOLD`: this target's SoC/vendor and flashing tool still need to be pinned
down. Once known, set the tool + `boot/` binaries here (the 2-part rule).
