/*
 * tegrarcm_v2 - native Windows (MSVC + libusb) cleaner-room RCM tool for
 * NVIDIA Jetson Orin (Tegra234).
 *
 * Implements the stage-1 RCM sequence from rcmbootcmd.txt:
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
 * STATUS: USB/APX layer + CLI + sequence driver are implemented. The exact
 * T234 RCM message framing (RcmWriteT23x) must be validated on real hardware;
 * it is kept in one place (rcm_send_frame) so it can be tuned without touching
 * the rest.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <errno.h>
#include <libusb.h>
#include "rcm_t234.h"

#define NVIDIA_VID 0x0955
#define USB_XFER_MAX 4096
#define USB_TIMEOUT 5000

/* Component ids for --download (order/values from tegrarcm_v2 symbols). */
enum rcm_comp {
    COMP_BCT_BR, COMP_MB1, COMP_PSC_BL1, COMP_BCT_MB1, COMP_BCT_MEM, COMP_BLOB,
    COMP_UNKNOWN
};

typedef struct {
    libusb_device_handle *h;
    int iface;
    uint8_t ep_in, ep_out;
} rcm_usb;

static const char *comp_name(enum rcm_comp c)
{
    switch (c) {
    case COMP_BCT_BR:  return "bct_br";
    case COMP_MB1:     return "mb1";
    case COMP_PSC_BL1: return "psc_bl1";
    case COMP_BCT_MB1: return "bct_mb1";
    case COMP_BCT_MEM: return "bct_mem";
    case COMP_BLOB:    return "blob";
    default:           return "?";
    }
}

static enum rcm_comp parse_comp(const char *s)
{
    if (!strcmp(s, "bct_br"))  return COMP_BCT_BR;
    if (!strcmp(s, "mb1"))     return COMP_MB1;
    if (!strcmp(s, "psc_bl1")) return COMP_PSC_BL1;
    if (!strcmp(s, "bct_mb1")) return COMP_BCT_MB1;
    if (!strcmp(s, "bct_mem")) return COMP_BCT_MEM;
    if (!strcmp(s, "blob"))    return COMP_BLOB;
    return COMP_UNKNOWN;
}

/* ---------------- USB / APX ---------------- */

static int usb_open_apx(rcm_usb *u)
{
    libusb_device **list = NULL;
    libusb_device *found = NULL;
    ssize_t cnt, i;
    struct libusb_config_descriptor *cfg = NULL;
    int iface_found = 0;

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
        return -1;
    }
    if (libusb_open(found, &u->h)) {
        fprintf(stderr, "libusb_open failed\n");
        libusb_free_device_list(list, 1);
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
                    else
                        u->ep_out = ep->bEndpointAddress;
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
        return -1;
    }
    libusb_claim_interface(u->h, u->iface);
    libusb_free_device_list(list, 1);
    return 0;
}

static int usb_write(rcm_usb *u, const uint8_t *buf, int len)
{
    while (len > 0) {
        int chunk = len > USB_XFER_MAX ? USB_XFER_MAX : len;
        int actual = 0;
        int rc = libusb_bulk_transfer(u->h, u->ep_out, (uint8_t *)buf, chunk, &actual, USB_TIMEOUT);
        if (rc != LIBUSB_SUCCESS) {
            fprintf(stderr, "usb write: %s\n", libusb_error_name(rc));
            return -1;
        }
        buf += actual;
        len -= actual;
        if (actual != chunk) break;
    }
    return 0;
}

static int usb_read(rcm_usb *u, uint8_t *buf, int len)
{
    int actual = 0;
    int rc = libusb_bulk_transfer(u->h, u->ep_in, buf, len, &actual, USB_TIMEOUT);
    if (rc != LIBUSB_SUCCESS) {
        fprintf(stderr, "usb read: %s\n", libusb_error_name(rc));
        return -1;
    }
    return actual;
}

/* ---------------- RCM framing ---------------- */

/*
 * Send one RCM message: a fixed header (rcm40 layout) followed by the payload.
 * The T234 download protocol assigns the component via `opcode args[0]`.
 * NOTE: the precise T234 values below are the clean-room defaults and must be
 * verified against the device; they are centralised here on purpose.
 */
static int rcm_send_frame(rcm_usb *u, uint32_t opcode, uint32_t arg0,
                          const uint8_t *payload, uint32_t payload_len)
{
    rcm40_msg_t msg;
    uint8_t *buf;
    int total;

    memset(&msg, 0, sizeof(msg));
    msg.rcm_version = RCM_VERSION_40;
    msg.opcode = opcode;
    msg.args[0] = (uint8_t)(arg0 & 0xff);
    msg.args[1] = (uint8_t)((arg0 >> 8) & 0xff);
    msg.payload_len = payload_len;
    msg.len_insecure = sizeof(msg) + payload_len;

    total = (int)sizeof(msg) + (int)payload_len;
    buf = (uint8_t *)malloc(total);
    if (!buf) return -1;
    memcpy(buf, &msg, sizeof(msg));
    if (payload_len)
        memcpy(buf + sizeof(msg), payload, payload_len);
    {
        int rc = usb_write(u, buf, total);
        free(buf);
        return rc;
    }
}

static uint8_t *read_file(const char *path, uint32_t *out_len)
{
    FILE *f = fopen(path, "rb");
    long sz;
    uint8_t *buf;
    if (!f) { fprintf(stderr, "cannot open %s\n", path); return NULL; }
    fseek(f, 0, SEEK_END);
    sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (sz <= 0) { fclose(f); fprintf(stderr, "%s is empty\n", path); return NULL; }
    buf = (uint8_t *)malloc((size_t)sz);
    if (!buf) { fclose(f); return NULL; }
    if (fread(buf, 1, (size_t)sz, f) != (size_t)sz) { free(buf); fclose(f); return NULL; }
    fclose(f);
    *out_len = (uint32_t)sz;
    return buf;
}

/* opcodes: best-effort RCM command ids (T234). Central place to tune. */
#define RCM_OP_NEW_SESSION 0x08u
#define RCM_OP_DOWNLOAD    0x04u
#define RCM_OP_POLLBL      0x09u
#define RCM_OP_UID         0x0Au

static int rcm_download(rcm_usb *u, enum rcm_comp c, const char *path)
{
    uint32_t len = 0;
    uint8_t *data = read_file(path, &len);
    int rc;
    if (!data) return -1;
    printf("download %-8s %s (%u bytes)\n", comp_name(c), path, len);
    rc = rcm_send_frame(u, RCM_OP_DOWNLOAD, (uint32_t)c, data, len);
    free(data);
    return rc;
}

/* ---------------- CLI ---------------- */

static void usage(void)
{
    printf("tegrarcm_v2 (native) - NVIDIA Jetson Orin T234 RCM\n"
           "usage: tegrarcm_v2 --chip <id> [--new_session] [--uid] [--skipuid]\n"
           "       [--download <name> <file>]... [--pollbl]\n"
           "names: bct_br mb1 psc_bl1 bct_mb1 bct_mem blob\n");
}

int main(int argc, char **argv)
{
    rcm_usb usb;
    int i;
    int new_session = 0, uid = 0, skipuid = 0, pollbl = 0;
    unsigned chip = 0x23;
    struct { enum rcm_comp c; const char *path; } dl[32];
    int ndl = 0;

    memset(&usb, 0, sizeof(usb));

    for (i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--new_session")) new_session = 1;
        else if (!strcmp(argv[i], "--uid")) uid = 1;
        else if (!strcmp(argv[i], "--skipuid")) skipuid = 1;
        else if (!strcmp(argv[i], "--pollbl")) pollbl = 1;
        else if (!strcmp(argv[i], "--chip") && i + 1 < argc)
            chip = (unsigned)strtoul(argv[++i], NULL, 0);
        else if (!strcmp(argv[i], "--download") && i + 2 < argc) {
            dl[ndl].c = parse_comp(argv[++i]);
            dl[ndl].path = argv[++i];
            ndl++;
        } else if (!strcmp(argv[i], "-h") || !strcmp(argv[i], "--help")) {
            usage(); return 0;
        }
        /* ignore: --instance/--ecid/--rcm/--listrcm/--oem/--read */
    }
    (void)chip;

    if (usb_open_apx(&usb) != 0)
        return 1;

    if (new_session) {
        printf("new_session\n");
        rcm_send_frame(&usb, RCM_OP_NEW_SESSION, 0, NULL, 0);
    }
    if (uid && !skipuid) {
        uint8_t buf[64];
        printf("query uid\n");
        rcm_send_frame(&usb, RCM_OP_UID, 0, NULL, 0);
        if (usb_read(&usb, buf, sizeof(buf)) > 0)
            printf("uid read ok\n");
    }
    for (i = 0; i < ndl; i++) {
        if (rcm_download(&usb, dl[i].c, dl[i].path) != 0) {
            fprintf(stderr, "download failed at %s\n", comp_name(dl[i].c));
            return 1;
        }
    }
    if (pollbl) {
        printf("pollbl\n");
        rcm_send_frame(&usb, RCM_OP_POLLBL, 0, NULL, 0);
    }

    printf("done\n");
    libusb_close(usb.h);
    libusb_exit(NULL);
    return 0;
}
