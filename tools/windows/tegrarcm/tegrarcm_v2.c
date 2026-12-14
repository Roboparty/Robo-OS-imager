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
#ifdef _WIN32
#include <windows.h>
#define msleep(ms) Sleep(ms)
#else
#include <unistd.h>
#define msleep(ms) usleep((ms) * 1000)
#endif
#include <libusb.h>
#include "rcm_t234.h"

static unsigned g_timeout = RCM_USB_TIMEOUT;

static int g_no_zlp = 0;
static int g_reset = 0;
static int g_tail_byte = 0;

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
    int     zlp;                 /* bootROM needs the ZLP terminator, NV3P does not */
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
    u->zlp = g_no_zlp ? 0 : 1;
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
                                      &actual, g_timeout);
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
    if (u->zlp && total > 0 && u->ep_out_maxpacket > 0 &&
        (total % u->ep_out_maxpacket) == 0) {
        int z = 0;
        libusb_bulk_transfer(u->h, u->ep_out, (uint8_t *)"", 0, &z, g_timeout);
    }
    return 0;
}

static int usb_read(rcm_usb *u, uint8_t *buf, int len)
{
    int actual = 0;
    int rc = libusb_bulk_transfer(u->h, u->ep_in, buf, len, &actual, g_timeout);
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
                                buf, RCM_UID_LENGTH, g_timeout);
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
static int rcm_download(rcm_usb *u, const char *path, int tail_byte)
{
    FILE *f;
    long sz;
    uint8_t *data;
    int rc;
    int zlp_save = u->zlp;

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
    if (tail_byte)
        u->zlp = 0;
    rc = usb_write(u, data, (int)sz);
    if (rc == 0 && tail_byte) {
        /* Terminate a 512-multiple transfer with a 1-byte short packet instead
         * of a ZLP: some MB1 builds only treat a short packet as EOF. */
        printf("  tail byte\n");
        rc = usb_write(u, (const uint8_t *)"\0", 1);
    }
    u->zlp = zlp_save;
    free(data);
    return rc;
}

/* ================= NV3P ("Tegra3p") applet protocol ================= */
/*
 * Speaks to the applet that MB2/UEFI starts after the RCM blob download.
 * Frame (both directions, little endian):
 *
 *   u32 type (1=cmd 2=data 3=ACK 4=NAK 8=status 9=complete)
 *   u32 code (== type for host frames)
 *   u64 seq
 *   u32 payload_len            (absent for type 3/4)
 *       payload
 *   u32 checksum = -(byte_sum(header16) + byte_sum(payload))
 *
 * Command opcodes travel in the payload's first u32.  See NV3P_PROTOCOL.md.
 */

#define NV3P_TYPE_CMD       1u
#define NV3P_TYPE_DATA      2u
#define NV3P_TYPE_ACK       3u
#define NV3P_TYPE_NAK       4u
#define NV3P_TYPE_STATUS    8u
#define NV3P_TYPE_COMPLETE  9u

#define NV3P_CHUNK          (1024u * 1024u)

typedef struct {
    rcm_usb  usb;
    uint64_t seq;
} nv3p_ctx;

static uint32_t nv3p_byte_sum(const uint8_t *p, size_t n)
{
    uint32_t s = 0;
    while (n--)
        s += *p++;
    return s;
}

static void nv3p_put32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v;       p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24);
}

static uint32_t nv3p_get32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void nv3p_put64(uint8_t *p, uint64_t v)
{
    nv3p_put32(p, (uint32_t)v);
    nv3p_put32(p + 4, (uint32_t)(v >> 32));
}

static uint64_t nv3p_get64(const uint8_t *p)
{
    return (uint64_t)nv3p_get32(p) | ((uint64_t)nv3p_get32(p + 4) << 32);
}

static uint32_t nv3p_crc32(uint32_t crc, const uint8_t *p, size_t n)
{
    size_t i;
    int k;
    crc = ~crc;
    for (i = 0; i < n; i++) {
        crc ^= p[i];
        for (k = 0; k < 8; k++)
            crc = (crc >> 1) ^ (0xEDB88320u & (uint32_t)(-(int32_t)(crc & 1u)));
    }
    return ~crc;
}

static int nv3p_read_exact(rcm_usb *u, uint8_t *buf, int len)
{
    int got = 0;
    while (got < len) {
        int n = usb_read(u, buf + got, len - got);
        if (n <= 0)
            return -1;
        got += n;
    }
    return 0;
}

/* Open the APX device and claim its vendor-specific (ff/ff/ff) interface. */
static int nv3p_open(nv3p_ctx *c)
{
    libusb_device **list = NULL;
    libusb_device *found = NULL;
    ssize_t cnt, i;
    struct libusb_config_descriptor *cfg = NULL;
    int ok = 0;

    memset(c, 0, sizeof(*c));
    c->usb.zlp = 0;
    if (libusb_init(NULL)) {
        fprintf(stderr, "libusb_init failed\n");
        return -1;
    }
    cnt = libusb_get_device_list(NULL, &list);
    if (cnt < 0) {
        fprintf(stderr, "device list failed\n");
        return -1;
    }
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
        fprintf(stderr, "no NVIDIA device (VID 0955) found\n");
        libusb_free_device_list(list, 1);
        libusb_exit(NULL);
        return -1;
    }
    if (libusb_open(found, &c->usb.h)) {
        fprintf(stderr, "libusb_open failed\n");
        libusb_free_device_list(list, 1);
        libusb_exit(NULL);
        return -1;
    }
    if (libusb_get_active_config_descriptor(found, &cfg) == 0) {
        int n, a, e;
        for (n = 0; n < cfg->bNumInterfaces && !ok; n++) {
            const struct libusb_interface *it = &cfg->interface[n];
            for (a = 0; a < it->num_altsetting; a++) {
                const struct libusb_interface_descriptor *id = &it->altsetting[a];
                if (id->bInterfaceClass != 0xff ||
                    id->bInterfaceSubClass != 0xff ||
                    id->bInterfaceProtocol != 0xff)
                    continue;
                c->usb.ep_in = c->usb.ep_out = 0;
                for (e = 0; e < id->bNumEndpoints; e++) {
                    const struct libusb_endpoint_descriptor *ep = &id->endpoint[e];
                    if ((ep->bmAttributes & LIBUSB_TRANSFER_TYPE_MASK) !=
                        LIBUSB_TRANSFER_TYPE_BULK)
                        continue;
                    if (ep->bEndpointAddress & LIBUSB_ENDPOINT_IN)
                        c->usb.ep_in = ep->bEndpointAddress;
                    else {
                        c->usb.ep_out = ep->bEndpointAddress;
                        c->usb.ep_out_maxpacket = ep->wMaxPacketSize;
                    }
                }
                if (c->usb.ep_in && c->usb.ep_out) {
                    c->usb.iface = id->bInterfaceNumber;
                    ok = 1;
                    break;
                }
            }
        }
        libusb_free_config_descriptor(cfg);
    }
    if (!ok) {
        fprintf(stderr, "no vendor-specific (ff/ff/ff) interface with 2 bulk endpoints\n");
        libusb_close(c->usb.h);
        libusb_free_device_list(list, 1);
        libusb_exit(NULL);
        return -1;
    }
    if (g_reset) {
        int rr = libusb_reset_device(c->usb.h);
        printf("usb reset: %s\n", rr ? libusb_error_name(rr) : "ok");
    }
    if (libusb_claim_interface(c->usb.h, c->usb.iface) != 0)
        fprintf(stderr, "warning: claim interface %d failed\n", c->usb.iface);
    libusb_free_device_list(list, 1);
    return 0;
}

static void nv3p_close(nv3p_ctx *c)
{
    usb_close(&c->usb);
}

/* Send one frame.  seq is advanced by the caller after a successful send. */
static int nv3p_send(nv3p_ctx *c, uint32_t type, const uint8_t *payload, uint32_t len)
{
    uint8_t hdr[16];
    uint8_t lenbuf[4];
    uint8_t cksbuf[4];
    uint32_t sum, cks;
    int with_len = (type != NV3P_TYPE_ACK && type != NV3P_TYPE_NAK);

    nv3p_put32(hdr + 0, type);
    nv3p_put32(hdr + 4, type);
    nv3p_put64(hdr + 8, c->seq);

    sum = nv3p_byte_sum(hdr, 16);
    if (len)
        sum += nv3p_byte_sum(payload, len);
    cks = (uint32_t)(0u - sum);
    nv3p_put32(lenbuf, len);
    nv3p_put32(cksbuf, cks);

    /* The applet arms a 16-byte read for the header, then a 4-byte read for the
     * length, then the payload, then the checksum.  Sending the frame as one
     * concatenated buffer makes the device NAK the OUT endpoint forever. */
    if (usb_write(&c->usb, hdr, 16))
        return -1;
    if (with_len && usb_write(&c->usb, lenbuf, 4))
        return -1;
    if (len && usb_write(&c->usb, payload, (int)len))
        return -1;
    return usb_write(&c->usb, cksbuf, 4);
}
/* Read one frame; returns 0 on success. */
static int nv3p_recv(nv3p_ctx *c, uint32_t *type, uint32_t *code,
                     uint8_t *payload, uint32_t cap, uint32_t *plen)
{
    uint8_t h[20];
    uint8_t ck[4];
    uint32_t len;

    if (nv3p_read_exact(&c->usb, h, 16)) {
        fprintf(stderr, "nv3p: reading header failed\n");
        return -1;
    }
    *type = nv3p_get32(h);
    *code = nv3p_get32(h + 4);

    if (*type == NV3P_TYPE_ACK || *type == NV3P_TYPE_NAK) {
        if (nv3p_read_exact(&c->usb, ck, 4))
            return -1;
        if (*type == NV3P_TYPE_NAK && nv3p_read_exact(&c->usb, ck, 4))
            return -1;
        if (plen)
            *plen = 0;
        return 0;
    }
    if (nv3p_read_exact(&c->usb, h + 16, 4))
        return -1;
    len = nv3p_get32(h + 16);
    if (len > cap) {
        fprintf(stderr, "nv3p: payload %u exceeds buffer %u\n", len, cap);
        return -1;
    }
    if (len && nv3p_read_exact(&c->usb, payload, (int)len))
        return -1;
    if (nv3p_read_exact(&c->usb, ck, 4))
        return -1;
    if (plen)
        *plen = len;
    return 0;
}

static void nv3p_print_status(uint32_t code, const uint8_t *payload, uint32_t len)
{
    if (len > 4) {
        char text[256];
        uint32_t n = len - 4;
        if (n > sizeof(text) - 1)
            n = sizeof(text) - 1;
        memcpy(text, payload + 4, n);
        text[n] = 0;
        printf("device status 0x%x: %s\n", code, text);
    } else {
        printf("device status 0x%x\n", code);
    }
}

/* Send a type-1 command frame (opcode + args), consume the ACK. */
static int nv3p_command(nv3p_ctx *c, uint32_t op, const uint8_t *arg, uint32_t arglen)
{
    uint8_t *payload;
    uint32_t len = 4 + arglen;
    int rc;
    uint32_t type, code;

    payload = (uint8_t *)malloc(len);
    if (!payload)
        return -1;
    nv3p_put32(payload, op);
    if (arglen)
        memcpy(payload + 4, arg, arglen);
    rc = nv3p_send(c, NV3P_TYPE_CMD, payload, len);
    free(payload);
    if (rc)
        return rc;
    c->seq++;

    if (nv3p_recv(c, &type, &code, NULL, 0, NULL))
        return -1;
    if (type != NV3P_TYPE_ACK) {
        fprintf(stderr, "nv3p: expected ACK for op %u, got type %u code %u\n",
                op, type, code);
        return -1;
    }
    return 0;
}

/* Read the type 8/9 reply that follows a command; returns device status. */
static int nv3p_reply(nv3p_ctx *c, uint32_t *status)
{
    uint8_t pay[1024];
    uint32_t type = 0, code = 0, len = 0;

    if (nv3p_recv(c, &type, &code, pay, sizeof(pay), &len))
        return -1;
    if (type == NV3P_TYPE_STATUS) {
        uint32_t st = len >= 4 ? nv3p_get32(pay) : code;
        nv3p_print_status(st, pay, len);
        /* acknowledge the status frame with opcode 9 */
        {
            uint8_t zero[8];
            memset(zero, 0, sizeof(zero));
            nv3p_command(c, 9, zero, 8);
        }
        if (status)
            *status = st;
        return -1;
    }
    if (type != NV3P_TYPE_COMPLETE) {
        fprintf(stderr, "nv3p: expected reply, got type %u code %u\n", type, code);
        return -1;
    }
    if (len < 4) {
        fprintf(stderr, "nv3p: short completion (%u bytes)\n", len);
        return -1;
    }
    if (status)
        *status = nv3p_get32(pay);
    return 0;
}

/* Data frame + ACK. */
static int nv3p_data(nv3p_ctx *c, const uint8_t *buf, uint32_t len)
{
    uint32_t type, code;

    if (nv3p_send(c, NV3P_TYPE_DATA, buf, len))
        return -1;
    c->seq++;
    if (nv3p_recv(c, &type, &code, NULL, 0, NULL))
        return -1;
    if (type != NV3P_TYPE_ACK) {
        fprintf(stderr, "nv3p: data frame not ACKed (type %u code %u)\n", type, code);
        return -1;
    }
    return 0;
}

/* Re-open the (re-enumerated) device and probe until the applet answers. */
static void nv3p_probe_loop(int seconds)
{
    int i;
    for (i = 0; i < seconds * 2; i++) {
        nv3p_ctx c;
        uint8_t op[4];
        uint8_t pay[128];
        uint32_t type = 0, code = 0, len = 0;
        struct libusb_device_descriptor d;
        libusb_device *dev;

        if (nv3p_open(&c) == 0) {
            dev = libusb_get_device(c.usb.h);
            if (dev && libusb_get_device_descriptor(dev, &d) == 0 &&
                d.idProduct != 0x7023) {
                /* still the bootROM/MB1 descriptor: force a port reset so the
                 * applet stack re-enumerates */
                int rr = libusb_reset_device(c.usb.h);
                printf("reset %04x:%04x -> %s\n", d.idVendor, d.idProduct,
                       rr ? libusb_error_name(rr) : "ok");
                nv3p_close(&c);
                msleep(1200);
                continue;
            }
            nv3p_put32(op, 1);
            g_timeout = 1000;
            if (nv3p_send(&c, NV3P_TYPE_CMD, op, 4) == 0) {
                c.seq++;
                if (nv3p_recv(&c, &type, &code, pay, sizeof(pay), &len) == 0) {
                    uint32_t k;
                    printf("applet replied: type %u code %u len %u\n", type, code, len);
                    for (k = 0; k + 4 <= len; k += 4)
                        printf("  [%u] 0x%08x\n", k, nv3p_get32(pay + k));
                    g_timeout = RCM_USB_TIMEOUT;
                    nv3p_close(&c);
                    return;
                }
            }
            nv3p_close(&c);
        }
        g_timeout = RCM_USB_TIMEOUT;
        msleep(500);
    }
    printf("applet did not answer in %d s\n", seconds);
}
/* Probe the applet on an already-open RCM handle (called right after the blob
 * download, while the device may still be switching from MB1 to MB2/UEFI). */
static void nv3p_probe_on(rcm_usb *u)
{
    nv3p_ctx c;
    int i;

    memset(&c, 0, sizeof(c));
    c.usb = *u;
    c.usb.zlp = 0;

    for (i = 0; i < 12; i++) {
        uint8_t op[4];
        uint8_t pay[128];
        uint32_t type = 0, code = 0, len = 0;

        nv3p_put32(op, 1);          /* opcode 1 = "is mb2 applet" */
        g_timeout = 800;
        if (nv3p_send(&c, NV3P_TYPE_CMD, op, 4) == 0) {
            c.seq++;
            if (nv3p_recv(&c, &type, &code, pay, sizeof(pay), &len) == 0) {
                uint32_t k;
                printf("applet replied: type %u code %u len %u\n", type, code, len);
                for (k = 0; k + 4 <= len; k += 4)
                    printf("  [%u] 0x%08x\n", k, nv3p_get32(pay + k));
                g_timeout = RCM_USB_TIMEOUT;
                return;
            }
        }
        printf("  probe %d: no response\n", i + 1);
        msleep(500);
    }
    g_timeout = RCM_USB_TIMEOUT;
    printf("applet did not answer\n");
}

static int nv3p_parse_path(const char *path, uint32_t *devtype,
                           uint32_t *instance, char *name, size_t namesz)
{
    static const struct { const char *s; uint32_t v; } devs[] = {
        { "sdmmc_boot", 0 }, { "sdmmc_user", 1 }, { "snor", 2 },
        { "spi", 3 }, { "sata", 4 }, { "sdcard", 6 }, { "ufs", 7 },
        { "ufs_user", 8 }, { "external", 9 }, { "rcm", 0xa }, { "nvme", 0xc },
        { NULL, 0 }
    };
    char tmp[128];
    char *p, *tok[4];
    int n = 0, i;
    size_t len = strlen(path);

    if (len == 0 || len >= sizeof(tmp)) {
        fprintf(stderr, "bad device path '%s'\n", path);
        return -1;
    }
    strcpy(tmp, path);
    p = tmp;
    if (*p == '/')
        p++;
    tok[n++] = p;
    while (*p && n < 4) {
        if (*p == '/') {
            *p = 0;
            tok[n++] = ++p;
        } else {
            p++;
        }
    }
    if (n != 3) {
        fprintf(stderr, "bad device path '%s' (want /<dev>/<inst>/<name>)\n", path);
        return -1;
    }
    for (i = 0; devs[i].s; i++) {
        if (!strcmp(devs[i].s, tok[0])) {
            *devtype = devs[i].v;
            break;
        }
    }
    if (!devs[i].s) {
        fprintf(stderr, "unknown device type '%s'\n", tok[0]);
        return -1;
    }
    *instance = (uint32_t)strtoul(tok[1], NULL, 0);
    if (strlen(tok[2]) >= namesz) {
        fprintf(stderr, "partition name too long\n");
        return -1;
    }
    strcpy(name, tok[2]);
    return 0;
}

static int nv3p_write_partition(const char *devpath, const char *file)
{
    nv3p_ctx c;
    uint32_t devtype = 0, instance = 0, status = 0, err = 0;
    char name[40];
    uint8_t req[64];
    uint8_t *buf;
    FILE *f;
    long sz;
    uint32_t crc = 0;
    int want_crc, rc = -1;

    if (nv3p_parse_path(devpath, &devtype, &instance, name, sizeof(name)))
        return 1;
    f = fopen(file, "rb");
    if (!f) {
        fprintf(stderr, "cannot open %s\n", file);
        return 1;
    }
    fseek(f, 0, SEEK_END);
    sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (sz <= 0) {
        fprintf(stderr, "%s is empty\n", file);
        fclose(f);
        return 1;
    }
    buf = (uint8_t *)malloc(NV3P_CHUNK);
    if (!buf) {
        fclose(f);
        return 1;
    }

    memset(req, 0, sizeof(req));
    nv3p_put32(req + 0, devtype);
    nv3p_put32(req + 4, instance);
    nv3p_put64(req + 16, (uint64_t)sz);
    memcpy(req + 24, name, strlen(name));

    printf("write %s (%ld bytes)\n", devpath, sz);
    if (nv3p_open(&c))
        goto out;
    if (nv3p_command(&c, 3, req, sizeof(req)))
        goto out_c;
    if (nv3p_reply(&c, &status))
        goto out_c;
    want_crc = (status == 4);
    if (status != 0 && status != 4) {
        fprintf(stderr, "open for write returned 0x%x\n", status);
        goto out_c;
    }
    while ((long)err < sz) {
        size_t want = (size_t)((sz - (long)err) > (long)NV3P_CHUNK
                               ? NV3P_CHUNK : (size_t)(sz - err));
        size_t got = fread(buf, 1, want, f);
        if (got != want) {
            fprintf(stderr, "read error on %s\n", file);
            goto out_c;
        }
        if (nv3p_data(&c, buf, (uint32_t)got))
            goto out_c;
        if (want_crc)
            crc = nv3p_crc32(crc, buf, got);
        err += (uint32_t)got;
    }
    if (want_crc) {
        uint8_t crcb[4];
        nv3p_put32(crcb, crc);
        if (nv3p_data(&c, crcb, 4))
            goto out_c;
    }
    if (nv3p_reply(&c, &status) || status != 0) {
        fprintf(stderr, "write failed (status 0x%x)\n", status);
        goto out_c;
    }
    printf("  ok\n");
    rc = 0;
out_c:
    nv3p_close(&c);
out:
    free(buf);
    fclose(f);
    return rc ? 1 : 0;
}

static int nv3p_erase_partition(const char *devpath)
{
    nv3p_ctx c;
    uint32_t devtype = 0, instance = 0, status = 0;
    char name[40];
    uint8_t req[64];
    int rc = 1;

    if (nv3p_parse_path(devpath, &devtype, &instance, name, sizeof(name)))
        return 1;
    memset(req, 0, sizeof(req));
    nv3p_put32(req + 0, devtype);
    nv3p_put32(req + 4, instance);
    memcpy(req + 24, name, strlen(name));

    printf("erase %s\n", devpath);
    if (nv3p_open(&c))
        return 1;
    if (nv3p_command(&c, 5, req, sizeof(req)))
        goto out;
    if (nv3p_reply(&c, &status))
        goto out;
    if (status != 0) {
        fprintf(stderr, "erase returned 0x%x\n", status);
        goto out;
    }
    if (nv3p_reply(&c, &status) || status != 0) {
        fprintf(stderr, "erase failed (status 0x%x)\n", status);
        goto out;
    }
    printf("  ok\n");
    rc = 0;
out:
    nv3p_close(&c);
    return rc;
}

static int nv3p_reboot(const char *action)
{
    nv3p_ctx c;
    uint8_t req[4];
    uint32_t status = 0;
    uint32_t v;
    int rc = 1;

    if (!strcmp(action, "coldboot"))
        v = 1;
    else if (!strcmp(action, "recovery"))
        v = 0;
    else {
        fprintf(stderr, "reboot action must be coldboot|recovery\n");
        return 1;
    }
    nv3p_put32(req, v);
    printf("reboot %s\n", action);
    if (nv3p_open(&c))
        return 1;
    if (nv3p_command(&c, 7, req, 4))
        goto out;
    if (nv3p_reply(&c, &status))
        goto out;
    printf("  device replied 0x%x\n", status);
    rc = 0;
out:
    nv3p_close(&c);
    return rc;
}

/* Probe: opcode 1 ("is cboot"), changes nothing on the device. */
static int nv3p_probe(void)
{
    nv3p_ctx c;
    uint32_t status = 0;
    int rc = 1;

    printf("probe applet\n");
    if (nv3p_open(&c))
        return 1;
    if (nv3p_command(&c, 1, NULL, 0))
        goto out;
    if (nv3p_reply(&c, &status))
        goto out;
    printf("  reply status 0x%x\n", status);
    rc = 0;
out:
    nv3p_close(&c);
    return rc;
}

/* Dump the APX device's descriptors (interfaces / endpoints / strings). */
static int usb_info(void)
{
    libusb_device **list = NULL;
    ssize_t cnt, i;

    if (libusb_init(NULL))
        return 1;
    cnt = libusb_get_device_list(NULL, &list);
    if (cnt < 0)
        return 1;
    for (i = 0; i < cnt; i++) {
        struct libusb_device_descriptor d;
        struct libusb_config_descriptor *cfg = NULL;
        libusb_device_handle *h = NULL;
        int n, a, e;

        if (libusb_get_device_descriptor(list[i], &d))
            continue;
        if (d.idVendor != NVIDIA_VID)
            continue;
        printf("device %04x:%04x  bus %u addr %u  bcdUSB %04x  bcdDevice %04x\n",
               d.idVendor, d.idProduct,
               libusb_get_bus_number(list[i]), libusb_get_device_address(list[i]),
               d.bcdUSB, d.bcdDevice);
        printf("  class %02x/%02x/%02x  numConfigs %u\n",
               d.bDeviceClass, d.bDeviceSubClass, d.bDeviceProtocol,
               d.bNumConfigurations);
        if (libusb_open(list[i], &h) == 0) {
            char s[256];
            if (libusb_get_string_descriptor_ascii(h, d.iManufacturer,
                                                   (unsigned char *)s, sizeof(s)) > 0)
                printf("  iManufacturer: %s\n", s);
            if (libusb_get_string_descriptor_ascii(h, d.iProduct,
                                                   (unsigned char *)s, sizeof(s)) > 0)
                printf("  iProduct:      %s\n", s);
            if (libusb_get_string_descriptor_ascii(h, d.iSerialNumber,
                                                   (unsigned char *)s, sizeof(s)) > 0)
                printf("  iSerial:       %s\n", s);
            libusb_close(h);
        }
        if (libusb_get_active_config_descriptor(list[i], &cfg) == 0) {
            printf("  config %u: %u interfaces\n", cfg->bConfigurationValue,
                   cfg->bNumInterfaces);
            for (n = 0; n < cfg->bNumInterfaces; n++) {
                const struct libusb_interface *it = &cfg->interface[n];
                for (a = 0; a < it->num_altsetting; a++) {
                    const struct libusb_interface_descriptor *id =
                        &it->altsetting[a];
                    printf("    iface %u alt %u class %02x/%02x/%02x  eps %u\n",
                           id->bInterfaceNumber, id->bAlternateSetting,
                           id->bInterfaceClass, id->bInterfaceSubClass,
                           id->bInterfaceProtocol, id->bNumEndpoints);
                    for (e = 0; e < id->bNumEndpoints; e++) {
                        const struct libusb_endpoint_descriptor *ep =
                            &id->endpoint[e];
                        printf("      ep 0x%02x attr 0x%02x maxpkt %u\n",
                               ep->bEndpointAddress, ep->bmAttributes,
                               ep->wMaxPacketSize);
                    }
                }
            }
            libusb_free_config_descriptor(cfg);
        }
        printf("\n");
    }
    libusb_free_device_list(list, 1);
    libusb_exit(NULL);
    return 0;
}

/* Raw bulk-OUT test: writes N bytes of 0xAA and reports what the device does. */
static int usb_rawtest(int len)
{
    rcm_usb u;
    uint8_t *b;
    int rc;

    if (usb_open_apx(&u))
        return 1;
    b = (uint8_t *)malloc((size_t)len);
    if (!b)
        return 1;
    memset(b, 0xAA, (size_t)len);
    printf("raw write %d bytes...\n", len);
    rc = usb_write(&u, b, len);
    printf("  -> %s\n", rc ? "FAILED" : "ok");
    free(b);
    usb_close(&u);
    return rc ? 1 : 0;
}

/* Raw bulk-IN probe: read N bytes and hex-dump whatever arrives. */
static int usb_rawread(int len)
{
    rcm_usb u;
    uint8_t *b;
    int n, i;

    if (usb_open_apx(&u))
        return 1;
    b = (uint8_t *)malloc((size_t)len);
    if (!b)
        return 1;
    g_timeout = 1500;
    n = usb_read(&u, b, len);
    printf("raw read %d -> %d bytes\n", len, n);
    for (i = 0; i < n; i++)
        printf("%02x%s", b[i], ((i & 15) == 15) ? "\n" : " ");
    printf("\n");
    free(b);
    usb_close(&u);
    return n < 0 ? 1 : 0;
}

/* ---------------- CLI ---------------- */

static void usage(void)
{
    printf("tegrarcm_v2 (native) - NVIDIA Jetson Orin T234 RCM\n"
           "usage: tegrarcm_v2 --chip <id> [<bootdev>] [--new_session] [--uid]\n"
           "       [--skipuid] [--pollbl] [--download <name> <file>]... [--list]\n"
           "names: bct_br mb1 psc_bl1 bct_mb1 bct_mem blob\n"
           "\n"
           "applet (NV3P) ops, run after the blob download:\n"
           "       --probe\n"
           "       --write <devpath> <file>\n"
           "       --erase <devpath>\n"
           "       --reboot coldboot|recovery\n"
           "devpath: /spi/0/<part>  /sdmmc_user/0/<part>  /nvme/0/<part>\n");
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
    int probe = 0, info = 0, probe_after = 0;
    int rawtest = 0, rawread = 0, probeloop = 0;
    const char *write_path = NULL, *write_file = NULL;
    const char *erase_path = NULL, *reboot_action = NULL;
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
        } else if (!strcmp(argv[i], "--probe")) probe = 1;
        else if (!strcmp(argv[i], "--info")) info = 1;
        else if (!strcmp(argv[i], "--no-zlp")) g_no_zlp = 1;
        else if (!strcmp(argv[i], "--reset-dev")) g_reset = 1;
        else if (!strcmp(argv[i], "--probe-after")) probe_after = 1;
        else if (!strcmp(argv[i], "--tail-byte")) g_tail_byte = 1;
        else if (!strcmp(argv[i], "--rawtest") && i + 1 < argc) rawtest = (int)strtol(argv[++i], NULL, 0);
        else if (!strcmp(argv[i], "--rawread") && i + 1 < argc) rawread = (int)strtol(argv[++i], NULL, 0);
        else if (!strcmp(argv[i], "--probe-loop") && i + 1 < argc) probeloop = (int)strtol(argv[++i], NULL, 0);
        else if (!strcmp(argv[i], "--write") && i + 2 < argc) {
            write_path = argv[++i];
            write_file = argv[++i];
        } else if (!strcmp(argv[i], "--erase") && i + 1 < argc) {
            erase_path = argv[++i];
        } else if (!strcmp(argv[i], "--reboot") && i + 1 < argc) {
            reboot_action = argv[++i];
        } else if (!strcmp(argv[i], "-h") || !strcmp(argv[i], "--help")) {
            usage();
            return 0;
        }
        /* ignore: --instance/--ecid/--rcm/--listrcm/--oem/--read */
    }
    (void)chip;

    /* Applet (NV3P) operations: device must already be running the blob. */
    if (rawtest)
        return usb_rawtest(rawtest);
    if (probeloop)
    {
        nv3p_probe_loop(probeloop);
        return 0;
    }
    if (rawread)
        return usb_rawread(rawread);
    if (info)
        return usb_info();
    if (probe)
        return nv3p_probe();
    if (write_path && write_file)
        return nv3p_write_partition(write_path, write_file);
    if (erase_path)
        return nv3p_erase_partition(erase_path);
    if (reboot_action)
        return nv3p_reboot(reboot_action);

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
            if (rcm_download(&u, dl[n].path, (g_tail_byte && !strcmp(dl[n].img->name, "blob"))) != 0) {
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
            if (rcm_download(&u, dl[n].path, (g_tail_byte && !strcmp(dl[n].img->name, "blob"))) != 0) {
                usb_close(&u);
                fprintf(stderr, "download failed at %s\n", dl[n].img->name);
                return 1;
            }
            state = (uint8_t)(state + 1);
            state_save(state);
        }
        if (opened) {
            usb_close(&u);
            if (probe_after)
                nv3p_probe_loop(30);
        }
    }

    printf("done (rcm_state: %u)\n", state);
    return 0;
}
