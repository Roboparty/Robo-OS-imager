# rkdeveloptool — native Windows build (MSVC)

`rkdeveloptool` (upstream: https://github.com/rockchip-linux/rkdeveloptool, v1.32)
builds natively on Windows with **cl.exe (MSVC)** + libusb-1.0. The upstream source
already carries `__MINGW32__` guards; the single source patch (`rkdeveloptool-windows.patch`)
changes those guards to `_WIN32` so the Windows branch is taken under both MinGW and MSVC.

## 1. Source patch

`patches/rkdeveloptool-windows.patch` — two `#ifndef __MINGW32__` -> `#if !defined(_WIN32)`
guard changes in `main.cpp` (the `/proc/self/exe` and two-arg `mkdir` paths).

## 2. POSIX shim (MSVC)

`tools/windows/build/shims/`:

- `win32_compat.h` — force-included (`/FI`): `strcasecmp->_stricmp`, `strdup->_strdup`,
  `mkdir->_mkdir`, `stat->_stat`, `S_ISREG`/`S_ISDIR`, `ssize_t`, `PATH_MAX`; pulls in the
  unistd/dirent shims below.
- `unistd.h` — `usleep`, `sleep`, `getpid` via the Win32 API.
- `dirent.h` — `opendir`/`readdir`/`closedir` via `FindFirstFile`.
- `pthread.h` — empty stub (included but never used).

## 3. Dependencies

- Visual Studio 2022 Build Tools: `VC.Tools.x86.x64` + `Windows11SDK.22621`
- libusb-1.0.30 (`libusb-1.0.30.7z`): use `include/libusb.h`, `VS2022/MS64/dll/libusb-1.0.lib`,
  and ship `VS2022/MS64/dll/libusb-1.0.dll` beside the exe.

## 4. Build

`tools/windows/build/build-msvc.ps1` locates VS via `vswhere`, runs `vcvars64`, then:

```bat
cl /nologo /O2 /EHsc /D_CRT_SECURE_NO_WARNINGS ^
   /I tools\windows\build\shims /FI tools\windows\build\shims\win32_compat.h ^
   /I <libusb>\include ^
   main.cpp crc.cpp RKBoot.cpp RKComm.cpp RKDevice.cpp RKImage.cpp RKLog.cpp RKScan.cpp ^
   /link /OUT:rkdeveloptool.exe <libusb>\VS2022\MS64\dll\libusb-1.0.lib
```

Plus `config.h` (`#define PACKAGE_VERSION "1.32"`, from `config.h.in`).

## 5. Runtime

`rkdeveloptool.exe` needs `libusb-1.0.dll` beside it, and the Rockchip device in
Maskrom/Loader mode bound to WinUSB (Zadig `2207:xxxx`) or the Rockchip DriverAssitant
VCOM driver.

> The earlier MinGW build (`g++ -static -Dstrcasecmp=_stricmp`) remains a valid fallback;
> it needs no shims and produces an equivalent UCRT-linked binary.
