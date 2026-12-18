@echo off
setlocal enabledelayedexpansion
rem Build the native MSVC (cl.exe) ports of rkdeveloptool and rpiboot.

set "VSWHERE=C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"
set "VS="
for /f "usebackq delims=" %%i in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VS=%%i"
if not defined VS (
    echo ERROR: MSVC Build Tools not found
    exit /b 1
)
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 (
    echo ERROR: vcvars64.bat failed
    exit /b 1
)

set "SHIMS=%~dp0shims"
set "LIBUSB=C:\Users\yjb23.MIKU\AppData\Local\Temp\opencode\ports\libusb"
set "RK=C:\Users\yjb23.MIKU\AppData\Local\Temp\opencode\ports\rkdeveloptool"
set "RP=C:\Users\yjb23.MIKU\AppData\Local\Temp\opencode\ports\usbboot"
set "ZLIB=C:\Users\yjb23.MIKU\AppData\Local\Temp\opencode\ports\zlib"
set "DTC=C:\Users\yjb23.MIKU\AppData\Local\Temp\opencode\ports\dtc"
set "SUNXI=C:\Users\yjb23.MIKU\AppData\Local\Temp\opencode\ports\sunxi-tools"
set "TEGRA=C:\Users\yjb23.MIKU\AppData\Local\Temp\opencode\ports\tegrarcm"
set "OUT=D:\openai\Robo-OS-imager\tools\windows"

rem ---- rkdeveloptool (C++) ----
echo === building rkdeveloptool ===
if not exist "%RK%\config.h" echo #define PACKAGE_VERSION "1.32"> "%RK%\config.h"
pushd "%RK%"
cl /nologo /O2 /EHsc /D_CRT_SECURE_NO_WARNINGS /I"%SHIMS%" /FI"%SHIMS%\win32_compat.h" /I"%LIBUSB%\include" main.cpp crc.cpp RKBoot.cpp RKComm.cpp RKDevice.cpp RKImage.cpp RKLog.cpp RKScan.cpp /link /OUT:rkdeveloptool.exe "%LIBUSB%\VS2022\MS64\dll\libusb-1.0.lib"
if errorlevel 1 ( popd & echo ERROR: rkdeveloptool build failed & exit /b 1 )
popd

rem ---- rpiboot (C) ----
echo === building rpiboot ===
pushd "%RP%"
cl /nologo /O2 /D_CRT_SECURE_NO_WARNINGS /I"%SHIMS%" /FI"%SHIMS%\win32_compat.h" /I"%LIBUSB%\include" main.c bootfiles.c decode_duid.c /link /OUT:rpiboot.exe "%LIBUSB%\VS2022\MS64\dll\libusb-1.0.lib"
if errorlevel 1 ( popd & echo ERROR: rpiboot build failed & exit /b 1 )
popd

rem ---- qdl (C, Qualcomm EDL flasher) ----
echo === building qdl ===
set "QDL=C:\Users\yjb23.MIKU\AppData\Local\Temp\opencode\ports\qdl"
set "LIBXML=C:\Users\yjb23.MIKU\AppData\Local\Temp\opencode\ports\libxml2"
echo #define VERSION "0dfd7f4"> "%QDL%\include\version.h"
pushd "%QDL%\src"
cl /nologo /O2 /D_CRT_SECURE_NO_WARNINGS /I"%SHIMS%" /FI"%SHIMS%\win32_compat.h" /I"%QDL%\include" /I"%QDL%\src" /I"%LIBXML%\include\libxml2" /I"%LIBUSB%\include" sahara.c util.c ux.c oscompat.c file.c file_nozip.c auto.c cli.c qud.c firehose.c image.c input_type.c io.c patch.c program.c programmer.c read.c sahara_config.c sha2.c sim.c ufs.c usb.c vip.c sparse.c gpt.c flashmap.c json.c contents.c pathbuf.c qdl.c "%SHIMS%\getopt_long.c" /link /OUT:qdl.exe "%LIBXML%\lib\x64\xml2.lib" "%LIBUSB%\VS2022\MS64\dll\libusb-1.0.lib" ws2_32.lib setupapi.lib cfgmgr32.lib advapi32.lib
if errorlevel 1 ( popd & echo ERROR: qdl build failed & exit /b 1 )
popd

rem ---- zlib (static lib) ----
echo === building zlib ===
pushd "%ZLIB%"
cl /nologo /O2 /c adler32.c compress.c crc32.c deflate.c gzclose.c gzlib.c gzread.c gzwrite.c infback.c inffast.c inflate.c inftrees.c trees.c uncompr.c zutil.c
lib /nologo /out:zlib.lib *.obj
popd

rem ---- libfdt (static lib) ----
echo === building libfdt ===
pushd "%DTC%\libfdt"
cl /nologo /O2 /I. /c fdt.c fdt_addresses.c fdt_check.c fdt_empty_tree.c fdt_overlay.c fdt_ro.c fdt_rw.c fdt_strerror.c fdt_sw.c fdt_wip.c
lib /nologo /out:libfdt.lib *.obj
popd

rem ---- sunxi-fel (C) ----
echo === building sunxi-fel ===
echo #define VERSION "6362299"> "%SUNXI%\version.h"
pushd "%SUNXI%"
cl /nologo /O2 /DNO_MMAP /D_CRT_SECURE_NO_WARNINGS /I. /Iinclude /I"%SHIMS%" /FI"%SHIMS%\win32_compat.h" /I"%LIBUSB%\include" /I"%ZLIB%" /I"%DTC%\libfdt" fel.c fit_image.c soc_info.c fel_lib.c progress.c fel-spiflash.c /link /OUT:sunxi-fel.exe "%LIBUSB%\VS2022\MS64\dll\libusb-1.0.lib" "%ZLIB%\zlib.lib" "%DTC%\libfdt\libfdt.lib" ws2_32.lib
if errorlevel 1 ( popd & echo ERROR: sunxi-fel build failed & exit /b 1 )
popd

rem ---- tegrarcm (C, NVIDIA Tegra RCM) ----
echo === building tegrarcm ===
pushd "%TEGRA%\src"
cl /nologo /O2 /std:c11 /D_CRT_SECURE_NO_WARNINGS /I. /I"%SHIMS%" /FI"%SHIMS%\win32_compat.h" /I"%LIBUSB%\include" main.c rcm.c nv3p.c usb.c debug.c aes-cmac-msvc.c rsa-pss-stub.c "%SHIMS%\getopt_long.c" /link /OUT:tegrarcm.exe "%LIBUSB%\VS2022\MS64\dll\libusb-1.0.lib" bcrypt.lib ws2_32.lib
if errorlevel 1 ( popd & echo ERROR: tegrarcm build failed & exit /b 1 )
popd

rem ---- tegrarcm_v2 (native T234 RCM) ----
echo === building tegrarcm_v2 ===
pushd "%OUT%\tegrarcm"
cl /nologo /O2 /std:c11 /D_CRT_SECURE_NO_WARNINGS /I. /I"%LIBUSB%\include" tegrarcm_v2.c /link /OUT:tegrarcm_v2.exe "%LIBUSB%\VS2022\MS64\dll\libusb-1.0.lib" ws2_32.lib
if errorlevel 1 ( popd & echo ERROR: tegrarcm_v2 build failed & exit /b 1 )
popd

rem ---- rkflash (native Rockusb driver flasher for Windows) ----
echo === building rkflash ===
pushd "%OUT%\rockusb"
cl /nologo /O2 /D_CRT_SECURE_NO_WARNINGS rkflash.c /link /OUT:rkflash.exe setupapi.lib cfgmgr32.lib user32.lib
if errorlevel 1 ( popd & echo ERROR: rkflash build failed & exit /b 1 )
popd

rem ---- install ----
echo === installing ===
copy /y "%RK%\rkdeveloptool.exe" "%OUT%\rkdeveloptool\" >nul
copy /y "%LIBUSB%\VS2022\MS64\dll\libusb-1.0.dll" "%OUT%\rkdeveloptool\libusb-1.0.dll" >nul
copy /y "%RP%\rpiboot.exe" "%OUT%\rpiboot\" >nul
copy /y "%LIBUSB%\VS2022\MS64\dll\libusb-1.0.dll" "%OUT%\rpiboot\libusb-1.0.dll" >nul
if not exist "%OUT%\qdl" mkdir "%OUT%\qdl"
copy /y "%QDL%\src\qdl.exe" "%OUT%\qdl\" >nul
copy /y "%LIBUSB%\VS2022\MS64\dll\libusb-1.0.dll" "%OUT%\qdl\libusb-1.0.dll" >nul
copy /y "%LIBXML%\bin\x64\xml2.dll" "%OUT%\qdl\xml2.dll" >nul
if not exist "%OUT%\sunxi-fel" mkdir "%OUT%\sunxi-fel"
copy /y "%SUNXI%\sunxi-fel.exe" "%OUT%\sunxi-fel\" >nul
copy /y "%LIBUSB%\VS2022\MS64\dll\libusb-1.0.dll" "%OUT%\sunxi-fel\libusb-1.0.dll" >nul
if not exist "%OUT%\tegrarcm" mkdir "%OUT%\tegrarcm"
copy /y "%TEGRA%\src\tegrarcm.exe" "%OUT%\tegrarcm\" >nul
copy /y "%LIBUSB%\VS2022\MS64\dll\libusb-1.0.dll" "%OUT%\tegrarcm\libusb-1.0.dll" >nul

echo === DONE ===
endlocal
