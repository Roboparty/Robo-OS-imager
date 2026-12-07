/*
 * Tegra RCM message framing — from the open-source tegrarcm (NVIDIA/tegrarcm),
 * used as the documented base for the T234 (Jetson Orin) native reimplementation.
 *
 * NOTE: tegrarcm_v2's "new_session / --download <name> <file>" extension is
 * v2-specific; the structs below cover the public RCM base (v1 / 0x35 / 0x40).
 */
#ifndef RCM_T234_H
#define RCM_T234_H

#include <stdint.h>

#define RCM_MIN_MSG_LENGTH 1024u

#define NVBOOT_VERSION(a, b) ((((a) & 0xffffu) << 16) | ((b) & 0xffffu))
#define RCM_VERSION_1  NVBOOT_VERSION(1, 0)
#define RCM_VERSION_35 NVBOOT_VERSION(0x35, 1)
#define RCM_VERSION_40 NVBOOT_VERSION(0x40, 1)

/* recovery-mode commands */
#define RCM_CMD_NONE               0x0u
#define RCM_CMD_SYNC               0x1u
#define RCM_CMD_DL_MINILOADER      0x4u
#define RCM_CMD_QUERY_BR_VERSION   0x5u
#define RCM_CMD_QUERY_RCM_VERSION  0x6u
#define RCM_CMD_QUERY_BD_VERSION   0x7u

#define RCM_AES_BLOCK_SIZE (128 / 8)
#define RCM_RSA_MODULUS_SIZE (2048 / 8)
#define RCM_RSA_SIG_SIZE RCM_RSA_MODULUS_SIZE

/* Host -> target message header (RCM v1) */
typedef struct {
    uint32_t len_insecure;
    uint8_t  cmac_hash[RCM_AES_BLOCK_SIZE];
    uint8_t  reserved[16];
    uint32_t opcode;
    uint32_t len_secure;
    uint32_t payload_len;
    uint32_t rcm_version;
    uint8_t  args[48];
    uint8_t  padding[16];
} rcm1_msg_t;

/* RCM v0x35 */
typedef struct {
    uint32_t len_insecure;
    uint8_t  modulus[RCM_RSA_MODULUS_SIZE];
    union {
        uint8_t cmac_hash[RCM_AES_BLOCK_SIZE];
        uint8_t rsa_pss_sig[RCM_RSA_SIG_SIZE];
    } object_sig;
    uint8_t  reserved[16];
    uint32_t ecid[4];
    uint32_t opcode;
    uint32_t len_secure;
    uint32_t payload_len;
    uint32_t rcm_version;
    uint8_t  args[48];
    uint8_t  padding[16];
} rcm35_msg_t;

/* RCM v0x40 */
typedef struct {
    uint32_t len_insecure;
    uint8_t  modulus[RCM_RSA_MODULUS_SIZE];
    struct {
        uint8_t cmac_hash[RCM_AES_BLOCK_SIZE];
        uint8_t rsa_pss_sig[RCM_RSA_SIG_SIZE];
    } object_sig;
    uint8_t  reserved[16];
    uint32_t ecid[4];
    uint32_t opcode;
    uint32_t len_secure;
    uint32_t payload_len;
    uint32_t rcm_version;
    uint8_t  args[48];
    uint8_t  padding[16];
} rcm40_msg_t;

/* security operating modes */
#define RCM_OP_MODE_PRE_PRODUCTION 0x1u
#define RCM_OP_MODE_DEVEL          0x3u
#define RCM_OP_MODE_ODM_SECURE     0x4u
#define RCM_OP_MODE_ODM_OPEN       0x5u
#define RCM_OP_MODE_ODM_SECURE_PKC 0x6u

#endif /* RCM_T234_H */
