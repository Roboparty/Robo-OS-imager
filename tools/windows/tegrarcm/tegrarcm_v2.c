/*
 * tegrarcm_v2 - native Windows (MSVC + libusb) reimplementation of NVIDIA's
 * closed-source `tegrarcm_v2` for Jetson Orin (Tegra234 / chip 0x23).
 *
 * Reverse-engineered from the official tegrarcm_v2 Linux ELF (functions
 * `mainT23x` / `tegrarcm_core_t23x.c`).  See rcm_t234.h and PROTOCOL.md.
 *
 * T234 RCM protocol (validated against the vendor binary):
 *
 *   --uid         USB control GET_DESCRIPTOR(string #3) -> chip ID (BR_CID).
 *   --new_session reset the host-side "rcm_state" counter to 0.
 *   --download    write the *raw* file bytes to the bulk OUT endpoint, in
 *                 state order.  There is NO RCM message header/framing for
 *                 T234 - the bootrom reads the self-describing blobs directly.
 *   --pollbl      read 68 bytes from the bulk IN endpoint (BL info).
 *
 * The RCM state is persisted in a 1-byte file "rcm_state" in the CWD, exactly
 * like the vendor tool, so the two-invocation sequence in rcmbootcmd.txt works:
 *
 *   tegrarcm_v2 --new_session --chip 0x23 0 --uid \
 *     --download bct_br  br_bct_BR.bct \
 *     --download mb1     mb1_t234_prod_aligned_sigheader.bin.encrypt \
 *     --download psc_bl1 psc_bl1_t234_prod_aligned_sigheader.bin.encrypt \
 *     --download bct_mb1 mb1_bct_MB1_sigheader.bct.encrypt
 *   tegrarcm_v2 --chip 0x23 0 --pollbl \
 *     --download bct_mem mem_rcm_sigheader.bct.encrypt \
 *     --download blob    blob.bin
 *
 * STATUS: reimplemented from the vendor binary's T23x path (see PROTOCOL.md)
 * and VERIFIED END-TO-END ON REAL HARDWARE (Jetson Orin NX 16GB, 0955:7323):
 *   --uid            -> BR_CID: 0x80012344... (chip 0x23), no timeout.
 *   --new_session    -> state 0.
 *   --download bct_br/mb1/psc_bl1/bct_mb1 -> all 4 sent, state 5.
 *   --pollbl         -> BL: version 1.4.0.4-t234-54845784-e89ea9bc.
 *   --download bct_mem/blob (81 MB) -> sent, state 8; the device then
 *   re-enumerated and exposed its storage as a USB mass-storage LUN.
 * The key protocol detail: no RCM message framing at all - the bootrom reads
 * raw image bytes on bulk OUT, and an image whose length is an exact multiple
 * of the 512-byte max packet size must be terminated with a zero-length packet.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <libusb.h>
#include "rcm_t234.h"

/* One requested --download <name> <file>. */
typedef struct {
    const rcm_image_t *img;
    const char        *path;
} rcm_download_t;

typedef struct {
    libusb_device_handle *h;
    int     iface;
    uint8_t ep_in, ep_out;
    uint16_t ep_out_maxpacket;   /* bulk OUT wMaxPacketSize (for ZLP framing) */
} rcm_usb;

/* ---------------- state file ---------------- */

static uint8_t state_load(void)
{
    FILE *f = fopen(RCM_STATE_FILE, "rb");
    uint8_t s = RCM_STATE_INIT;
    if (f) {
        if (fread(&s, 1, 1, f) != 1)
            s = RCM_STATE_INIT;
        fclose(f);
    }
    return s;
}

static void state_save(uint8_t s)
{
    FILE *f = fopen(RCM_STATE_FILE, "wb");
    if (f) {
        fwrite(&s, 1, 1, f);
        fclose(f);
    }
}

/* ---------------- USB / APX ---------------- */

static int usb_open_apx(rcm_usb *u)
{
    libusb_device **list = NULL;
    libusb_device *found = NULL;
    ssize_t cnt, i;
    struct libusb_config_descriptor *cfg = NULL;
    int iface_found = 0;

    memset(u, 0, sizeof(*u));
    if (libusb_init(NULL)) {
        fprintf(stderr, "libusb_init failed\n");
        return -1;
    }
    cnt = libusb_get_device_list(NULL, &list);
    if (cnt < 0) { fprintf(stderr, "device list failed\n"); return -1; }

    for (i = 0; i < cnt; i++) {
        struct libusb_device_descriptor d;
        if (libusb_get_device_descriptor(list[i], &d))
            continue;
        if (d.idVendor == NVIDIA_VID) {
            found = list[i];
            printf("APX device: %04x:%04x\n", d.idVendor, d.idProduct);
            break;
        }
    }
    if (!found) {
        fprintf(stderr, "no NVIDIA APX (RCM) device found (VID 0955)\n");
        libusb_free_device_list(list, 1);
        libusb_exit(NULL);
        return -1;
    }
    if (libusb_open(found, &u->h)) {
        fprintf(stderr, "libusb_open failed\n");
        libusb_free_device_list(list, 1);
        libusb_exit(NULL);
        return -1;
    }
    if (libusb_get_active_config_descriptor(found, &cfg) == 0) {
        int n, a;
        for (n = 0; n < cfg->bNumInterfaces && !iface_found; n++) {
            const struct libusb_interface *it = &cfg->interface[n];
            for (a = 0; a < it->num_altsetting; a++) {
                const struct libusb_interface_descriptor *id = &it->altsetting[a];
                int e;
                for (e = 0; e < id->bNumEndpoints; e++) {
                    const struct libusb_endpoint_descriptor *ep = &id->endpoint[e];
                    if ((ep->bmAttributes & LIBUSB_TRANSFER_TYPE_MASK) != LIBUSB_TRANSFER_TYPE_BULK)
                        continue;
                    if (ep->bEndpointAddress & LIBUSB_ENDPOINT_IN)
                        u->ep_in = ep->bEndpointAddress;
                    else {
                        u->ep_out = ep->bEndpointAddress;
                        u->ep_out_maxpacket = ep->wMaxPacketSize;
                    }
                }
                if (u->ep_in && u->ep_out) {
                    u->iface = id->bInterfaceNumber;
                    iface_found = 1;
                    break;
                }
            }
        }
        libusb_free_config_descriptor(cfg);
    }
    if (!iface_found) {
        fprintf(stderr, "no bulk endpoints on APX device\n");
        libusb_close(u->h);
        libusb_free_device_list(list, 1);
        libusb_exit(NULL);
        return -1;
    }
    if (libusb_claim_interface(u->h, u->iface) != 0)
        fprintf(stderr, "warning: claim interface %d failed\n", u->iface);
    libusb_free_device_list(list, 1);
    return 0;
}

static void usb_close(rcm_usb *u)
{
    if (u->h) {
        libusb_release_interface(u->h, u->iface);
        libusb_close(u->h);
        u->h = NULL;
    }
    libusb_exit(NULL);
}

static int usb_write(rcm_usb *u, const uint8_t *buf, int len)
{
    int total = len;
    while (len > 0) {
        int chunk = len > (int)RCM_USB_XFER_MAX ? (int)RCM_USB_XFER_MAX : len;
        int actual = 0;
        int rc = libusb_bulk_transfer(u->h, u->ep_out, (uint8_t *)buf, chunk,
                                      &actual, RCM_USB_TIMEOUT);
        if (rc != LIBUSB_SUCCESS) {
            fprintf(stderr, "usb write: %s\n", libusb_error_name(rc));
            return -1;
        }
        buf += actual;
        len -= actual;
        if (actual != chunk)
            break;
    }

    /* End-of-transfer framing: when the total length is an exact multiple of the
     * endpoint max packet size, follow with a zero-length packet.  The T234
     * bootROM uses the ZLP as the transfer terminator and will otherwise never
     * finish reading (br_bct_BR.bct is exactly 8192 = 16 * 512 bytes). */
    if (total > 0 && u->ep_out_maxpacket > 0 && (total % u->ep_out_maxpacket) == 0) {
        int z = 0;
        libusb_bulk_transfer(u->h, u->ep_out, (uint8_t *)"", 0, &z, RCM_USB_TIMEOUT);
    }
    return 0;
}

static int usb_read(rcm_usb *u, uint8_t *buf, int len)
{
    int actual = 0;
    int rc = libusb_bulk_transfer(u->h, u->ep_in, buf, len, &actual, RCM_USB_TIMEOUT);
    if (rc != LIBUSB_SUCCESS) {
        fprintf(stderr, "usb read: %s\n", libusb_error_name(rc));
        return -1;
    }
    return actual;
}

/* ---------------- RCM operations ---------------- */

/* --uid : read the chip ID via USB control GET_DESCRIPTOR(string #3). */
static int uid_read(rcm_usb *u)
{
    uint8_t buf[RCM_UID_LENGTH];
    char id[64];
    int n, i, len, idlen = 0;

    n = libusb_control_transfer(u->h,
                                RCM_UID_BM_REQUEST_TYPE, RCM_UID_BREQUEST,
                                RCM_UID_WVALUE, RCM_UID_WINDEX,
                                buf, RCM_UID_LENGTH, RCM_USB_TIMEOUT);
    if (n < 0) {
        fprintf(stderr, "uid control read: %s\n", libusb_error_name(n));
        return -1;
    }
    if (n < 4) {
        fprintf(stderr, "uid: short response (%d bytes)\n", n);
        return -1;
    }

    /* Response is a USB string descriptor: buf[0]=bLength, buf[1]=0x03,
     * buf[2:]=UTF-16LE code units of the chip-ID hex string.  The bootROM
     * stores the hex digits reversed, so collect each code unit's low byte and
     * reverse to get the canonical BR_CID (e.g. 0x80012344... for chip 0x23). */
    len = buf[0];
    if (len > n) len = n;
    for (i = 2; i + 1 < len; i += 2) {
        char c = (char)buf[i];
        if ((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'))
            id[idlen++] = c;
        else
            break;
    }
    for (i = 0; i < idlen / 2; i++) {
        char t = id[i];
        id[i] = id[idlen - 1 - i];
        id[idlen - 1 - i] = t;
    }
    id[idlen] = '\0';
    printf("BR_CID: 0x%s\n", id);
    return 0;
}

/* --pollbl : read the 68-byte bootloader info block from bulk IN. */
static int pollbl_read(rcm_usb *u)
{
    uint8_t buf[RCM_POLLBL_LENGTH];
    uint32_t err = 0;

    if (usb_read(u, buf, RCM_POLLBL_LENGTH) < 0)
        return -1;

    memcpy(&err, buf + RCM_POLLBL_ERR_OFFSET, sizeof(err));
    printf("BL: version %s\n", (char *)buf);
    printf(" last_boot_error: %u\n", err);
    return 0;
}

/* --download : write the raw file bytes to bulk OUT (no RCM framing on T234). */
static int rcm_download(rcm_usb *u, const char *path)
{
    FILE *f;
    long sz;
    uint8_t *data;
    int rc;

    f = fopen(path, "rb");
    if (!f) { fprintf(stderr, "cannot open %s\n", path); return -1; }
    fseek(f, 0, SEEK_END);
    sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (sz <= 0) { fclose(f); fprintf(stderr, "%s is empty\n", path); return -1; }

    data = (uint8_t *)malloc((size_t)sz);
    if (!data) { fclose(f); return -1; }
    if (fread(data, 1, (size_t)sz, f) != (size_t)sz) {
        free(data); fclose(f); return -1;
    }
    fclose(f);

    printf("download %s (%ld bytes)\n", path, sz);
    rc = usb_write(u, data, (int)sz);
    free(data);
    return rc;
}

/* ---------------- CLI ---------------- */

static void usage(void)
{
    printf("tegrarcm_v2 (native) - NVIDIA Jetson Orin T234 RCM\n"
           "usage: tegrarcm_v2 --chip <id> [<bootdev>] [--new_session] [--uid]\n"
           "       [--skipuid] [--pollbl] [--download <name> <file>]... [--list]\n"
           "names: bct_br mb1 psc_bl1 bct_mb1 bct_mem blob\n");
}

static const rcm_image_t *find_image(const char *name)
{
    size_t i;
    for (i = 0; i < RCM_IMAGE_TABLE_LEN; i++)
        if (!strcmp(rcm_image_table[i].name, name))
            return &rcm_image_table[i];
    return NULL;
}

int main(int argc, char **argv)
{
    int i, n;
    int new_session = 0, uid = 0, skipuid = 0, pollbl = 0, list_only = 0;
    unsigned chip = 0x23;
    rcm_download_t dl[32];
    int ndl = 0;
    uint8_t state;

    for (i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--new_session")) new_session = 1;
        else if (!strcmp(argv[i], "--uid")) uid = 1;
        else if (!strcmp(argv[i], "--skipuid")) skipuid = 1;
        else if (!strcmp(argv[i], "--pollbl")) pollbl = 1;
        else if (!strcmp(argv[i], "--list")) list_only = 1;
        else if (!strcmp(argv[i], "--chip") && i + 1 < argc) {
            chip = (unsigned)strtoul(argv[++i], NULL, 0);
            /* optional second value (boot device / instance) is ignored */
            if (i + 1 < argc && argv[i + 1][0] != '-') i++;
        } else if (!strcmp(argv[i], "--download") && i + 2 < argc) {
            const rcm_image_t *img = find_image(argv[i + 1]);
            if (!img) {
                fprintf(stderr, "unknown download image '%s'\n", argv[i + 1]);
                return 1;
            }
            if (ndl < 32) {
                dl[ndl].img  = img;
                dl[ndl].path = argv[i + 2];
                ndl++;
            }
            i += 2;
        } else if (!strcmp(argv[i], "-h") || !strcmp(argv[i], "--help")) {
            usage();
            return 0;
        }
        /* ignore: --instance/--ecid/--rcm/--listrcm/--oem/--read */
    }
    (void)chip;

    if (list_only) {
        rcm_usb u;
        if (usb_open_apx(&u) == 0)
            usb_close(&u);
        return 0;
    }

    /* ---- state machine ---- */
    state = state_load();
    printf("rcm_state: %u -> starting\n", state);

    if (new_session) {
        state = RCM_STATE_INIT;
        state_save(state);
        printf("new_session\n");
    }

    /* --uid : 0 -> 1 */
    if (uid && !skipuid && state == RCM_STATE_INIT) {
        rcm_usb u;
        printf("query uid\n");
        if (usb_open_apx(&u) != 0)
            return 1;
        if (uid_read(&u) == 0) {
            state = RCM_STATE_BCT_BR;
            state_save(state);
        }
        usb_close(&u);
    }

    /* phase-1 downloads (bct_br/mb1/psc_bl1/bct_mb1): state 1 -> 5 */
    {
        rcm_usb u;
        int opened = 0;
        for (n = 0; n < ndl; n++) {
            if (dl[n].img->phase > RCM_STATE_BCT_MB1)
                continue; /* phase-2 image */
            if (state != dl[n].img->phase) {
                fprintf(stderr, "note: skip %s (state %u != required %u)\n",
                        dl[n].img->name, state, dl[n].img->phase);
                continue;
            }
            if (!opened) {
                if (usb_open_apx(&u) != 0)
                    return 1;
                opened = 1;
            }
            if (rcm_download(&u, dl[n].path) != 0) {
                usb_close(&u);
                fprintf(stderr, "download failed at %s\n", dl[n].img->name);
                return 1;
            }
            state = (uint8_t)(state + 1);
            state_save(state);
        }
        if (opened)
            usb_close(&u);
    }

    /* --pollbl : 5 -> 6 */
    if (pollbl && state == RCM_STATE_BL_READY) {
        rcm_usb u;
        printf("pollbl\n");
        if (usb_open_apx(&u) != 0)
            return 1;
        if (pollbl_read(&u) == 0) {
            state = RCM_STATE_BCT_MEM;
            state_save(state);
        }
        usb_close(&u);
    }

    /* phase-2 downloads (bct_mem/blob): state 6 -> 8 */
    {
        rcm_usb u;
        int opened = 0;
        for (n = 0; n < ndl; n++) {
            if (dl[n].img->phase < RCM_STATE_BCT_MEM)
                continue; /* phase-1 image */
            if (state != dl[n].img->phase) {
                fprintf(stderr, "note: skip %s (state %u != required %u)\n",
                        dl[n].img->name, state, dl[n].img->phase);
                continue;
            }
            if (!opened) {
                if (usb_open_apx(&u) != 0)
                    return 1;
                opened = 1;
            }
            if (rcm_download(&u, dl[n].path) != 0) {
                usb_close(&u);
                fprintf(stderr, "download failed at %s\n", dl[n].img->name);
                return 1;
            }
            state = (uint8_t)(state + 1);
            state_save(state);
        }
        if (opened)
            usb_close(&u);
    }

    printf("done (rcm_state: %u)\n", state);
    return 0;
}
