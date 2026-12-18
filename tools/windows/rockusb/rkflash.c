/*
 * rkflash.c - Rockchip Maskrom/Loader flasher for the official Rockusb driver.
 *
 * On Windows the Rockchip bootROM expects the vendor control requests 0x0471
 * (DDR/SRAM init) and 0x0472 (usbplug) to be sent through Rockchip's
 * rockusb.sys driver.  WinUSB / libusb cannot complete these transfers on the
 * RK3588 bootROM (they time out and leave EP0 wedged).
 *
 * rockusb.sys exposes:
 *   DeviceIoControl(0x8000A000) - vendor request 0x0471 (input = chunk bytes)
 *   DeviceIoControl(0x8000A004) - vendor request 0x0472 (input = chunk bytes)
 *   path + "\PIPE00" (GENERIC_READ)  - bulk IN  (UFI data / CSW)
 *   path + "\PIPE01" (GENERIC_WRITE) - bulk OUT (UFI CBW / data)
 *
 * The UFI CBW/CSW layout and the CRC-CCITT framing follow rkdeveloptool.
 * Windows side is built with MSVC (cl.exe), like the other bundled tools.
 */

#define _CRT_SECURE_NO_WARNINGS
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <setupapi.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <wchar.h>

#pragma comment(lib, "setupapi.lib")
#pragma comment(lib, "cfgmgr32.lib")

/* {a5dcbf10-6530-11d2-901f-00c04fb951ed} */
static const GUID GUID_DEVINTERFACE_USB_DEVICE_LOCAL = {
    0xA5DCBF10, 0x6530, 0x11D2, { 0x90, 0x1F, 0x00, 0xC0, 0x4F, 0xB9, 0x51, 0xED }
};

#define IOCTL_RK_VENDOR_471  0x8000A000u
#define IOCTL_RK_VENDOR_472  0x8000A004u
#define IOCTL_RK_GET_CONFIG  0x00220000u

#define MAX_DEVICES 16
#define MAX_PATH_W  1024

typedef struct {
    wchar_t path[MAX_PATH_W];
    unsigned vid;
    unsigned pid;
    int is_loader;
    int mode_known;
} RK_DEVICE;

typedef struct {
    HANDLE hr;
    HANDLE hw;
    uint32_t tag;
} RK_LOADER;

static void die(const char *msg) {
    fprintf(stderr, "rkflash: %s (err=%lu)\n", msg, GetLastError());
}

/* ------------------------------------------------------------------ */
/* Device enumeration and mode detection                               */
/* ------------------------------------------------------------------ */

static int open_base(const wchar_t *path, HANDLE *out) {
    HANDLE h = CreateFileW(path, GENERIC_READ | GENERIC_WRITE,
                           FILE_SHARE_READ | FILE_SHARE_WRITE, NULL,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE) {
        /* Some class descriptors only grant read+write via GENERIC_RW, but
           retry with read-only in case the security descriptor is stricter. */
        h = CreateFileW(path, GENERIC_READ,
                        FILE_SHARE_READ | FILE_SHARE_WRITE, NULL,
                        OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    }
    if (h == INVALID_HANDLE_VALUE) return 0;
    *out = h;
    return 1;
}

/* Query rockusb.sys for the cached USB configuration descriptor and look at
   the bulk OUT endpoint: Maskrom bootROM uses 0x02, usbplug Loader uses 0x01. */
static int detect_mode(const wchar_t *path, int *is_loader) {
    HANDLE h;
    unsigned char buf[512];
    DWORD n = 0;
    int out_ep = -1;
    if (!open_base(path, &h)) return 0;
    if (!DeviceIoControl(h, IOCTL_RK_GET_CONFIG, NULL, 0, buf, sizeof(buf), &n, NULL)) {
        CloseHandle(h);
        return 0;
    }
    CloseHandle(h);
    if (n < 2 || buf[1] != 0x02) return 0;
    {
        DWORD i = 0;
        while (i + 2 <= n) {
            unsigned char len = buf[i];
            unsigned char type = buf[i + 1];
            if (len < 2 || i + len > n) break;
            if (type == 0x05 && len >= 7) {
                unsigned char addr = buf[i + 2];
                if ((addr & 0x80) == 0) out_ep = addr;
            }
            i += len;
        }
    }
    if (out_ep == 0x01) { *is_loader = 1; return 1; }
    if (out_ep == 0x02) { *is_loader = 0; return 1; }
    return 0;
}

static int path_contains_rockchip(const wchar_t *path) {
    const wchar_t *p = path;
    while (*p) {
        if ((p[0] == 'r' || p[0] == 'R') &&
            (p[1] == 'o' || p[1] == 'O') &&
            (p[2] == 'c' || p[2] == 'C') &&
            (p[3] == 'k' || p[3] == 'K') &&
            (p[4] == 'c' || p[4] == 'C') &&
            (p[5] == 'h' || p[5] == 'H') &&
            (p[6] == 'i' || p[6] == 'I') &&
            (p[7] == 'p' || p[7] == 'P')) return 1;
        p++;
    }
    return 0;
}

static unsigned parse_hex_after(const wchar_t *path, const wchar_t *key) {
    /* case-insensitive substring search then hex parse (e.g. pid_350b) */
    wchar_t low[MAX_PATH_W];
    wchar_t keylow[32];
    size_t i, kl = wcslen(key);
    lstrcpynW(low, path, MAX_PATH_W);
    CharLowerBuffW(low, (DWORD)wcslen(low));
    for (i = 0; i < kl && i < 31; i++) keylow[i] = key[i];
    keylow[kl] = 0;
    CharLowerBuffW(keylow, (DWORD)kl);
    {
        wchar_t *p = wcsstr(low, keylow);
        if (!p) return 0;
        p += kl;
        unsigned v = 0;
        while ((*p >= '0' && *p <= '9') || (*p >= 'a' && *p <= 'f')) {
            v <<= 4;
            if (*p <= '9') v |= (unsigned)(*p - '0');
            else v |= (unsigned)(*p - 'a' + 10);
            p++;
        }
        return v;
    }
}

static int enumerate_devices(RK_DEVICE *devs, int maxdevs) {
    HDEVINFO set;
    int count = 0;
    set = SetupDiGetClassDevsW(&GUID_DEVINTERFACE_USB_DEVICE_LOCAL, NULL, NULL,
                               DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
    if (set == INVALID_HANDLE_VALUE) return 0;
    for (DWORD idx = 0; count < maxdevs; idx++) {
        SP_DEVICE_INTERFACE_DATA did;
        DWORD req = 0;
        SP_DEVICE_INTERFACE_DETAIL_DATA_W *detail;
        wchar_t low[MAX_PATH_W];
        did.cbSize = sizeof(did);
        if (!SetupDiEnumDeviceInterfaces(set, NULL, &GUID_DEVINTERFACE_USB_DEVICE_LOCAL, idx, &did))
            break;
        SetupDiGetDeviceInterfaceDetailW(set, &did, NULL, 0, &req, NULL);
        if (req == 0) continue;
        detail = (SP_DEVICE_INTERFACE_DETAIL_DATA_W *)malloc(req + sizeof(wchar_t));
        if (!detail) continue;
        detail->cbSize = sizeof(SP_DEVICE_INTERFACE_DETAIL_DATA_W);
        if (!SetupDiGetDeviceInterfaceDetailW(set, &did, detail, req, &req, NULL)) {
            free(detail);
            continue;
        }
        lstrcpynW(low, detail->DevicePath, MAX_PATH_W);
        CharLowerBuffW(low, (DWORD)wcslen(low));
        if (wcsstr(low, L"vid_2207&pid_")) {
            RK_DEVICE *d = &devs[count];
            memset(d, 0, sizeof(*d));
            lstrcpynW(d->path, detail->DevicePath, MAX_PATH_W);
            d->vid = parse_hex_after(detail->DevicePath, L"vid_");
            d->pid = parse_hex_after(detail->DevicePath, L"pid_");
            if (detect_mode(d->path, &d->is_loader)) d->mode_known = 1;
            else {
                d->is_loader = path_contains_rockchip(d->path) ? 1 : 0;
                d->mode_known = 0;
            }
            count++;
        }
        free(detail);
    }
    SetupDiDestroyDeviceInfoList(set);
    return count;
}

static int cmd_ld(void) {
    RK_DEVICE devs[MAX_DEVICES];
    int n = enumerate_devices(devs, MAX_DEVICES);
    if (n == 0) {
        printf("not found any devices!\n");
        return 1;
    }
    for (int i = 0; i < n; i++) {
        printf("DevNo=%d\tVid=0x%04x,Pid=0x%04x,LocationID=%d\t%s\n",
               i + 1, devs[i].vid, devs[i].pid, i + 1,
               devs[i].is_loader ? "Loader" : "Maskrom");
    }
    return 0;
}

/* ------------------------------------------------------------------ */
/* Loader (UFI over PIPE00/PIPE01)                                     */
/* ------------------------------------------------------------------ */

static int pipe_open_handle(const wchar_t *path, const wchar_t *pipe,
                            DWORD access, DWORD share, HANDLE *out) {
    wchar_t full[MAX_PATH_W + 32];
    if (swprintf(full, MAX_PATH_W + 32, L"%ls%ls", path, pipe) < 0) return 0;
    HANDLE h = CreateFileW(full, access, share, NULL, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL | FILE_FLAG_OVERLAPPED, NULL);
    if (h == INVALID_HANDLE_VALUE) return 0;
    *out = h;
    return 1;
}

static int loader_open(const RK_DEVICE *dev, RK_LOADER *ld) {
    memset(ld, 0, sizeof(*ld));
    ld->hr = INVALID_HANDLE_VALUE;
    ld->hw = INVALID_HANDLE_VALUE;
    if (!pipe_open_handle(dev->path, L"\\PIPE00", GENERIC_READ, FILE_SHARE_READ, &ld->hr)) {
        fprintf(stderr, "rkflash: open PIPE00 failed (err=%lu)\n", GetLastError());
        return 0;
    }
    if (!pipe_open_handle(dev->path, L"\\PIPE01", GENERIC_WRITE, FILE_SHARE_WRITE, &ld->hw)) {
        fprintf(stderr, "rkflash: open PIPE01 failed (err=%lu)\n", GetLastError());
        CloseHandle(ld->hr);
        ld->hr = INVALID_HANDLE_VALUE;
        return 0;
    }
    ld->tag = 0x10000000u;
    return 1;
}

static void loader_close(RK_LOADER *ld) {
    if (ld->hr != INVALID_HANDLE_VALUE && ld->hr) CloseHandle(ld->hr);
    if (ld->hw != INVALID_HANDLE_VALUE && ld->hw) CloseHandle(ld->hw);
    ld->hr = ld->hw = INVALID_HANDLE_VALUE;
}

static int io_xfer(HANDLE h, int is_write, void *buf, DWORD len, DWORD timeout_ms, DWORD *done) {
    OVERLAPPED ov;
    HANDLE ev;
    DWORD n = 0;
    BOOL ok;
    DWORD err;
    memset(&ov, 0, sizeof(ov));
    ev = CreateEventW(NULL, TRUE, FALSE, NULL);
    if (!ev) return 0;
    ov.hEvent = ev;
    ok = is_write ? WriteFile(h, buf, len, &n, &ov) : ReadFile(h, buf, len, &n, &ov);
    err = GetLastError();
    if (!ok && err == ERROR_IO_PENDING) {
        DWORD w = WaitForSingleObject(ev, timeout_ms);
        if (w != WAIT_OBJECT_0) {
            CancelIoEx(h, &ov);
            CloseHandle(ev);
            return 0;
        }
        ok = GetOverlappedResult(h, &ov, &n, FALSE);
    }
    CloseHandle(ev);
    if (!ok) return 0;
    *done = n;
    return 1;
}

static int ufi_command(RK_LOADER *ld, unsigned char op, unsigned char flags,
                       unsigned char cbwlen, uint32_t xlen, uint32_t addr, uint16_t count,
                       unsigned char reserved, const void *out_data, void *in_data,
                       DWORD timeout_ms) {
    unsigned char cbw[31];
    unsigned char csw[13];
    DWORD done = 0;
    uint32_t tag = ++ld->tag;
    memset(cbw, 0, sizeof(cbw));
    cbw[0] = 0x55; cbw[1] = 0x53; cbw[2] = 0x42; cbw[3] = 0x43; /* USBC */
    memcpy(cbw + 4, &tag, 4);
    memcpy(cbw + 8, &xlen, 4);
    cbw[12] = flags;
    cbw[13] = 0; /* LUN */
    cbw[14] = cbwlen;
    cbw[15] = op;
    cbw[16] = reserved;
    /* dwAddress and usLength are big-endian inside CBWCB (rkdeveloptool's
       EndianU32_LtoB / EndianU16_LtoB stored little-endian => BE bytes). */
    cbw[17] = (unsigned char)(addr >> 24);
    cbw[18] = (unsigned char)(addr >> 16);
    cbw[19] = (unsigned char)(addr >> 8);
    cbw[20] = (unsigned char)(addr);
    cbw[22] = (unsigned char)(count >> 8);
    cbw[23] = (unsigned char)(count);

    if (!io_xfer(ld->hw, 1, cbw, 31, timeout_ms, &done) || done != 31) return 0;
    if ((flags & 0x80) && xlen > 0) {
        if (!in_data) return 0;
        if (!io_xfer(ld->hr, 0, in_data, xlen, timeout_ms, &done)) return 0;
        /* Short transfers can occur only for reads; UFI asks for xlen bytes. */
        if (done != xlen) return 0;
    } else if (!(flags & 0x80) && xlen > 0 && out_data) {
        DWORD off = 0;
        while (off < xlen) {
            DWORD chunk = xlen - off;
            if (chunk > 65536) chunk = 65536;
            if (!io_xfer(ld->hw, 1, (void *)((const unsigned char *)out_data + off),
                         chunk, timeout_ms, &done) || done != chunk) return 0;
            off += done;
        }
    }
    memset(csw, 0, sizeof(csw));
    if (!io_xfer(ld->hr, 0, csw, 13, timeout_ms, &done) || done != 13) return 0;
    if (memcmp(csw, "USBS", 4) != 0) {
        fprintf(stderr, "rkflash: bad CSW signature %02x %02x %02x %02x\n",
                csw[0], csw[1], csw[2], csw[3]);
        return 0;
    }
    if (memcmp(csw + 4, &tag, 4) != 0) {
        fprintf(stderr, "rkflash: CSW tag mismatch\n");
        return 0;
    }
    if (csw[12] != 0) {
        fprintf(stderr, "rkflash: UFI command 0x%02x failed, CSW status=%u\n", op, csw[12]);
        return 0;
    }
    return 1;
}

static int find_device(int want_loader, RK_DEVICE *out) {
    RK_DEVICE devs[MAX_DEVICES];
    for (int attempt = 0; attempt < 100; attempt++) {
        int n = enumerate_devices(devs, MAX_DEVICES);
        for (int i = 0; i < n; i++) {
            if (devs[i].is_loader == want_loader) {
                *out = devs[i];
                return 1;
            }
        }
        if (attempt == 0 && want_loader) {
            /* The Loader may still be enumerating right after db. */
        }
        Sleep(200);
    }
    return 0;
}

static int find_device_once(int want_loader, RK_DEVICE *out) {
    RK_DEVICE devs[MAX_DEVICES];
    int n = enumerate_devices(devs, MAX_DEVICES);
    for (int i = 0; i < n; i++) {
        if (devs[i].is_loader == want_loader && devs[i].mode_known) {
            *out = devs[i];
            return 1;
        }
    }
    for (int i = 0; i < n; i++) {
        if (devs[i].is_loader == want_loader) {
            *out = devs[i];
            return 1;
        }
    }
    return 0;
}

static int cmd_rci(void) {
    RK_DEVICE dev;
    RK_LOADER ld;
    unsigned char info[16];
    if (!find_device_once(1, &dev)) {
        fprintf(stderr, "rkflash: no Loader device\n");
        return 1;
    }
    if (!loader_open(&dev, &ld)) return 1;
    if (!ufi_command(&ld, 0x1B, 0x80, 6, 16, 0, 0, 0, NULL, info, 5000)) {
        loader_close(&ld);
        return 1;
    }
    printf("Chip Info:");
    for (int i = 0; i < 16; i++) printf(" %02x", info[i]);
    printf("\n");
    loader_close(&ld);
    return 0;
}

static int cmd_cs(const wchar_t *arg) {
    RK_DEVICE dev;
    RK_LOADER ld;
    unsigned long code = wcstoul(arg, NULL, 0);
    if (!find_device_once(1, &dev)) {
        fprintf(stderr, "rkflash: no Loader device\n");
        return 1;
    }
    if (!loader_open(&dev, &ld)) return 1;
    if (!ufi_command(&ld, 0x2A, 0x00, 6, 0, 0, 0, (unsigned char)code, NULL, NULL, 5000)) {
        loader_close(&ld);
        return 1;
    }
    printf("Change storage OK (code=%lu)\n", code);
    loader_close(&ld);
    return 0;
}

static int cmd_wl(const wchar_t *arg_lba, const wchar_t *arg_file) {
    RK_DEVICE dev;
    RK_LOADER ld;
    uint32_t lba = (uint32_t)wcstoul(arg_lba, NULL, 0);
    FILE *f;
    long long fsize = 0, written = 0;
    unsigned char *buf;
    const size_t chunk = 128 * 512; /* DEFAULT_RW_LBA = 128 in rkdeveloptool */
    int last_pct = -1;
    if (!find_device_once(1, &dev)) {
        fprintf(stderr, "rkflash: no Loader device (is the board in Loader mode? run db first)\n");
        return 1;
    }
    f = _wfopen(arg_file, L"rb");
    if (!f) {
        fprintf(stderr, "rkflash: cannot open image\n");
        return 1;
    }
    if (_fseeki64(f, 0, SEEK_END) != 0) { fclose(f); return 1; }
    fsize = _ftelli64(f);
    _fseeki64(f, 0, SEEK_SET);
    buf = (unsigned char *)malloc(chunk);
    if (!buf) { fclose(f); return 1; }
    if (!loader_open(&dev, &ld)) { free(buf); fclose(f); return 1; }
    printf("Write LBA from file (0%%)\n");
    fflush(stdout);
    while (written < fsize) {
        size_t r = fread(buf, 1, chunk, f);
        unsigned long sectors;
        if (r == 0) break;
        sectors = (unsigned long)((r + 511) / 512);
        memset(buf + r, 0, sectors * 512 - r);
        if (!ufi_command(&ld, 0x15, 0x00, 0x0a, (uint32_t)(sectors * 512), lba,
                         (uint16_t)sectors, 0, buf, NULL, 30000)) {
            fprintf(stderr, "rkflash: Write LBA failed at lba %u\n", lba);
            loader_close(&ld);
            free(buf);
            fclose(f);
            return 1;
        }
        lba += (uint32_t)sectors;
        written += (long long)r;
        {
            int pct = fsize > 0 ? (int)((written * 100) / fsize) : 100;
            if (pct != last_pct) {
                printf("Write LBA from file (%d%%)\n", pct);
                fflush(stdout);
                last_pct = pct;
            }
        }
    }
    loader_close(&ld);
    free(buf);
    fclose(f);
    if (written != fsize) {
        fprintf(stderr, "rkflash: short read/write (%lld of %lld)\n", written, fsize);
        return 1;
    }
    if (last_pct != 100) printf("Write LBA from file (100%%)\n");
    return 0;
}

static int cmd_rl(const wchar_t *arg_lba, const wchar_t *arg_count, const wchar_t *arg_file) {
    RK_DEVICE dev;
    RK_LOADER ld;
    uint32_t lba = (uint32_t)wcstoul(arg_lba, NULL, 0);
    unsigned long remain = wcstoul(arg_count, NULL, 0);
    FILE *f = _wfopen(arg_file, L"wb");
    if (!f) return 1;
    if (!find_device_once(1, &dev)) { fclose(f); fprintf(stderr, "rkflash: no Loader device\n"); return 1; }
    if (!loader_open(&dev, &ld)) { fclose(f); return 1; }
    while (remain > 0) {
        unsigned long sectors = remain > 128 ? 128 : remain;
        unsigned char *buf = (unsigned char *)malloc(sectors * 512);
        if (!buf) break;
        if (!ufi_command(&ld, 0x14, 0x80, 0x0a, (uint32_t)(sectors * 512), lba,
                         (uint16_t)sectors, 0, NULL, buf, 10000)) {
            free(buf);
            fprintf(stderr, "rkflash: Read LBA failed at lba %u\n", lba);
            loader_close(&ld); fclose(f); return 1;
        }
        fwrite(buf, 1, sectors * 512, f);
        free(buf);
        lba += (uint32_t)sectors;
        remain -= sectors;
    }
    loader_close(&ld);
    fclose(f);
    return 0;
}

static int cmd_rd(void) {
    RK_DEVICE dev;
    RK_LOADER ld;
    if (!find_device_once(1, &dev)) {
        fprintf(stderr, "rkflash: no Loader device\n");
        return 1;
    }
    if (!loader_open(&dev, &ld)) return 1;
    if (!ufi_command(&ld, 0xFF, 0x00, 6, 0, 0, 0, 0, NULL, NULL, 5000)) {
        loader_close(&ld);
        return 1;
    }
    printf("Reset Device OK.\n");
    loader_close(&ld);
    return 0;
}

static int cmd_ef(const wchar_t *arg_count) {
    RK_DEVICE dev;
    RK_LOADER ld;
    unsigned long count = arg_count ? wcstoul(arg_count, NULL, 0) : 32768;
    if (!find_device_once(1, &dev)) {
        fprintf(stderr, "rkflash: no Loader device\n");
        return 1;
    }
    if (!loader_open(&dev, &ld)) return 1;
    while (count > 0) {
        unsigned long n = count > 0xFFFF ? 0xFFFF : count;
        if (!ufi_command(&ld, 0x25, 0x00, 0x0a, 0, 0, (uint16_t)n, 0, NULL, NULL, 30000)) {
            fprintf(stderr, "rkflash: ERASE_LBA failed\n");
            loader_close(&ld);
            return 1;
        }
        count -= n;
    }
    printf("Erase OK\n");
    loader_close(&ld);
    return 0;
}

/* ------------------------------------------------------------------ */
/* Maskrom: download bootloader via rockusb.sys vendor IOCTLs          */
/* ------------------------------------------------------------------ */

static uint16_t crc_ccitt16(const unsigned char *p, size_t n) {
    uint16_t crc = 0xFFFF;
    while (n--) {
        unsigned char ch = *p++;
        for (int i = 0; i < 8; i++) {
            int bit = 0x80 >> i;
            if (crc & 0x8000) { crc = (uint16_t)(crc << 1); crc ^= 0x1021; }
            else crc = (uint16_t)(crc << 1);
            if (ch & bit) crc ^= 0x1021;
        }
    }
    return crc;
}

static uint32_t rd_le32(const unsigned char *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static int send_entry_chunks(HANDLE h, DWORD ioctl, const unsigned char *data, DWORD dsize) {
    int pend = 0;
    DWORD padded = dsize;
    unsigned char *p;
    uint16_t crc;
    DWORD total, off;
    if (dsize % 4096 == 4095) {
        padded = dsize + 1;
    } else if (dsize % 4096 == 4094) {
        pend = 1;
    }
    p = (unsigned char *)calloc((size_t)padded + 4, 1);
    if (!p) return 0;
    memcpy(p, data, dsize);
    crc = crc_ccitt16(p, padded);
    p[padded] = (unsigned char)(crc >> 8);
    p[padded + 1] = (unsigned char)(crc & 0xFF);
    total = padded + 2;
    off = 0;
    while (off < total) {
        DWORD n = total - off > 4096 ? 4096 : total - off;
        DWORD ret = 0;
        if (!DeviceIoControl(h, ioctl, p + off, n, NULL, 0, &ret, NULL) || ret != n) {
            fprintf(stderr, "rkflash: vendor request 0x%04x failed at offset %lu/%lu (err=%lu)\n",
                    ioctl == IOCTL_RK_VENDOR_471 ? 0x0471 : 0x0472, off, total, GetLastError());
            free(p);
            return 0;
        }
        off += n;
    }
    if (pend) {
        unsigned char zero = 0;
        DWORD ret = 0;
        if (!DeviceIoControl(h, ioctl, &zero, 1, NULL, 0, &ret, NULL)) {
            fprintf(stderr, "rkflash: vendor request pad packet failed (err=%lu)\n", GetLastError());
            free(p);
            return 0;
        }
    }
    free(p);
    return 1;
}

static int cmd_db(const wchar_t *arg_file) {
    FILE *f;
    long long fsize;
    unsigned char *b;
    RK_DEVICE dev;
    HANDLE h;
    struct { unsigned char *data; DWORD size; DWORD delay; DWORD ioctl; } entries[16];
    int nents = 0;
    int c471, c472;
    uint32_t off471, off472;
    int sz471, sz472;
    if (!find_device_once(0, &dev)) {
        fprintf(stderr, "rkflash: no Maskrom device\n");
        return 1;
    }
    f = _wfopen(arg_file, L"rb");
    if (!f) {
        fprintf(stderr, "rkflash: cannot open loader\n");
        return 1;
    }
    _fseeki64(f, 0, SEEK_END);
    fsize = _ftelli64(f);
    _fseeki64(f, 0, SEEK_SET);
    if (fsize < 64 || fsize > 128LL * 1024 * 1024) {
        fprintf(stderr, "rkflash: invalid loader size %lld\n", fsize);
        fclose(f);
        return 1;
    }
    b = (unsigned char *)malloc((size_t)fsize);
    if (!b) { fclose(f); return 1; }
    if (fread(b, 1, (size_t)fsize, f) != (size_t)fsize) {
        fclose(f); free(b); return 1;
    }
    fclose(f);
    if (memcmp(b, "LDR ", 4) != 0 && memcmp(b, "BOOT", 4) != 0) {
        fprintf(stderr, "rkflash: not an RKBOOT loader\n");
        free(b);
        return 1;
    }
    c471 = b[25]; off471 = rd_le32(b + 26); sz471 = b[30];
    c472 = b[31]; off472 = rd_le32(b + 32); sz472 = b[36];
    if (c471 < 0 || c471 > 8 || c472 < 0 || c472 > 8 || sz471 < 57 || sz472 < 57) {
        fprintf(stderr, "rkflash: bad RKBOOT header\n");
        free(b);
        return 1;
    }
    for (int i = 0; i < c471 && nents < 16; i++) {
        uint64_t e = (uint64_t)off471 + (uint64_t)i * (uint64_t)sz471;
        uint64_t doff, dsize;
        if (e + (uint64_t)(58 + sz471) > (uint64_t)fsize || e + 57 > (uint64_t)fsize) break;
        doff = rd_le32(b + e + 45);
        dsize = rd_le32(b + e + 49);
        if (doff + dsize > (uint64_t)fsize) { fprintf(stderr, "rkflash: bad 471 entry %d\n", i); free(b); return 1; }
        entries[nents].data = b + doff;
        entries[nents].size = (DWORD)dsize;
        entries[nents].delay = rd_le32(b + e + 53);
        entries[nents].ioctl = IOCTL_RK_VENDOR_471;
        nents++;
    }
    for (int i = 0; i < c472 && nents < 16; i++) {
        uint64_t e = (uint64_t)off472 + (uint64_t)i * (uint64_t)sz472;
        uint64_t doff, dsize;
        if (e + 57 > (uint64_t)fsize) break;
        doff = rd_le32(b + e + 45);
        dsize = rd_le32(b + e + 49);
        if (doff + dsize > (uint64_t)fsize) { fprintf(stderr, "rkflash: bad 472 entry %d\n", i); free(b); return 1; }
        entries[nents].data = b + doff;
        entries[nents].size = (DWORD)dsize;
        entries[nents].delay = rd_le32(b + e + 53);
        entries[nents].ioctl = IOCTL_RK_VENDOR_472;
        nents++;
    }
    if (!open_base(dev.path, &h)) {
        fprintf(stderr, "rkflash: open maskrom device failed (err=%lu)\n", GetLastError());
        free(b);
        return 1;
    }
    printf("Downloading bootloader...\n");
    fflush(stdout);
    for (int i = 0; i < nents; i++) {
        if (entries[i].size == 0) continue;
        if (!send_entry_chunks(h, entries[i].ioctl, entries[i].data, entries[i].size)) {
            CloseHandle(h);
            free(b);
            return 1;
        }
        if (entries[i].delay) Sleep(entries[i].delay);
    }
    CloseHandle(h);
    free(b);
    Sleep(1000);
    printf("Downloading bootloader succeeded.\n");
    fflush(stdout);
    /* Wait for the Loader to re-enumerate. */
    {
        RK_DEVICE ldev;
        if (find_device(1, &ldev)) {
            printf("Loader device found.\n");
            return 0;
        }
        fprintf(stderr, "rkflash: Loader device did not enumerate after db\n");
        return 1;
    }
}

int wmain(int argc, wchar_t **argv) {
    if (argc < 2) {
        fwprintf(stderr,
            L"usage:\n"
            L"  rkflash ld\n"
            L"  rkflash db <loader.bin>\n"
            L"  rkflash rci\n"
            L"  rkflash cs <storage>\n"
            L"  rkflash wl <lba> <file>\n"
            L"  rkflash rl <lba> <count> <outfile>\n"
            L"  rkflash ef [sectors]\n"
            L"  rkflash rd\n");
        return 2;
    }
    if (wcscmp(argv[1], L"ld") == 0) return cmd_ld();
    if (wcscmp(argv[1], L"db") == 0 && argc >= 3) return cmd_db(argv[2]);
    if (wcscmp(argv[1], L"rci") == 0) return cmd_rci();
    if (wcscmp(argv[1], L"cs") == 0 && argc >= 3) return cmd_cs(argv[2]);
    if (wcscmp(argv[1], L"wl") == 0 && argc >= 4) return cmd_wl(argv[2], argv[3]);
    if (wcscmp(argv[1], L"rl") == 0 && argc >= 5) return cmd_rl(argv[2], argv[3], argv[4]);
    if (wcscmp(argv[1], L"ef") == 0) return cmd_ef(argc >= 3 ? argv[2] : NULL);
    if (wcscmp(argv[1], L"rd") == 0) return cmd_rd();
    fwprintf(stderr, L"rkflash: unknown or incomplete command\n");
    return 2;
}
