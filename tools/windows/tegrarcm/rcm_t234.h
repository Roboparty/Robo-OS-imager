/*
 * rcm_t234.h — Tegra234 (Jetson Orin) RCM protocol constants.
 *
 * Reverse-engineered from NVIDIA's closed-source `tegrarcm_v2` Linux ELF
 * (function `mainT23x` / `tegrarcm_core_t23x.c`). The T234 bootrom RCM path is
 * fundamentally different from the classic T20/T30/T114/T124 (`NVIDIA/tegrarcm`)
 * and even from T186/T194/T210: it has *no* RCM message framing at all.
 *
 * Key findings (validated against the vendor binary, see PROTOCOL.md):
 *
 *   1. --uid        -> USB control GET_DESCRIPTOR(string #3) = chip ID (BR_CID).
 *   2. --new_session-> reset a host-side "rcm_state" counter to 0.
 *   3. --download   -> write the *raw* file bytes to the bulk OUT endpoint,
 *                      in state order.  No header, no opcode, no CMAC.
 *   4. --pollbl     -> read 68 bytes from the bulk IN endpoint (BL info).
 *   5. The RCM state is persisted in a 1-byte file "rcm_state" in the CWD, so
 *      the two-invocation sequence in rcmbootcmd.txt works across process runs.
 *
 * State machine (persisted in "rcm_state"):
 *
 *     0 --uid--> 1 --bct_br--> 2 --mb1--> 3 --psc_bl1--> 4 --bct_mb1--> 5
 *     5 --pollbl--> 6 --bct_mem--> 7 --blob--> 8
 */
#ifndef RCM_T234_H
#define RCM_T234_H

#include <stdint.h>

/* APX device (RCM / recovery mode) vendor ID. */
#define NVIDIA_VID 0x0955u

/* USB control request used by --uid (== NvTegraUsbCtrlReadTimeout in the
 * vendor binary): bmRequestType 0x80, bRequest GET_DESCRIPTOR (6),
 * wValue 0x0303 (descriptor type 3 = STRING, index 3 = iSerialNumber). */
#define RCM_UID_BM_REQUEST_TYPE 0x80u
#define RCM_UID_BREQUEST        0x06u
#define RCM_UID_WVALUE          0x0303u
#define RCM_UID_WINDEX          0x0000u
#define RCM_UID_LENGTH          130u  /* 0x82 */

/* --pollbl reads 68 bytes (0x44) from bulk IN: version string (NUL-terminated)
 * followed by a u32 last_boot_error at offset 64. */
#define RCM_POLLBL_LENGTH       68u
#define RCM_POLLBL_ERR_OFFSET   64u

/* Bulk transfer chunk size used by the vendor NvTegraUsbWriteTimeout. */
#define RCM_USB_XFER_MAX        0x4000u  /* 16 KiB */
#define RCM_USB_TIMEOUT         5000u

/* High-speed bulk endpoint max packet size (the APX device reports 512).
 * Used for end-of-transfer ZLP framing: a bulk-OUT write whose total length is
 * an exact multiple of this must be followed by a zero-length packet, otherwise
 * the bootROM keeps waiting for the transfer terminator and never ACKs. */
#define RCM_USB_MAXPACKET       512u

/* Persisted state file name (matches the vendor binary). */
#define RCM_STATE_FILE          "rcm_state"

/* RCM state values. */
#define RCM_STATE_INIT          0u
#define RCM_STATE_BCT_BR        1u
#define RCM_STATE_MB1           2u
#define RCM_STATE_PSC_BL1       3u
#define RCM_STATE_BCT_MB1       4u
#define RCM_STATE_BL_READY      5u
#define RCM_STATE_BCT_MEM       6u
#define RCM_STATE_BLOB          7u
#define RCM_STATE_DONE          8u

/* Ordered image table (phase == required RCM state before sending). */
typedef struct {
    const char *name;
    uint8_t     phase;
} rcm_image_t;

static const rcm_image_t rcm_image_table[] = {
    { "bct_br",   RCM_STATE_BCT_BR  },
    { "mb1",      RCM_STATE_MB1     },
    { "psc_bl1",  RCM_STATE_PSC_BL1 },
    { "bct_mb1",  RCM_STATE_BCT_MB1 },
    { "bct_mem",  RCM_STATE_BCT_MEM },
    { "blob",     RCM_STATE_BLOB    },
};
#define RCM_IMAGE_TABLE_LEN (sizeof(rcm_image_table) / sizeof(rcm_image_table[0]))

#endif /* RCM_T234_H */
