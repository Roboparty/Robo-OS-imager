/*
 * sun60iw2 (A733) eMMC / SMHC2 register definitions + FEL thunk interface.
 *
 * 参考来源:
 *   - u-boot: drivers/mmc/sunxi_mmc.h  (struct mmc_reg_v4p1)
 *   - u-boot: arch/arm/include/asm/arch-sunxi/plat-sun60iw2p1/clock_autogen.h
 *   - DTS:   sun60iw2p1.dtsi (sdc2: sdmmc@4022000)
 *   - linux: drivers/mmc/host/sunxi-mmc.c
 */
#ifndef SUN60IW2_MMC_H
#define SUN60IW2_MMC_H

#include <stdint.h>

/* ---------- 物理地址 ---------- */
#define SMHC2_BASE          0x04022000u   /* sdc2 = eMMC 控制器 */
#define CCM_BASE            0x02002000u   /* CCU */

#define CCM_SMHC2_CLK_REG   (CCM_BASE + 0x0d20u)
#define CCM_SMHC2_BGR_REG   (CCM_BASE + 0x0d2cu)

/* SMHC2 时钟寄存器位 (clock_autogen.h) */
#define SMHC2_CLK_GATING_ON (1u << 31)
#define SMHC2_CLK_SRC_SEL_OFFSET     24
#define SMHC2_CLK_SRC_SEL_SYS_24M    0u
#define SMHC2_CLK_FACTOR_N_OFFSET    8
#define SMHC2_CLK_FACTOR_M_OFFSET    0

/*
 * SMHC2 时钟 (ccu_mp): module_clk = parent / (2^p) / m
 *   parent 由 src 选择: 0=sys24M 1=peri0-800M 2=peri0-600M 3=peri1-800M 4=peri1-600M
 *   p = 2 的幂分频 (字段 bits[12:8], 直接用)
 *   m = 线性分频 (字段 bits[4:0], 硬件值 = m-1, 字段 0 表示 m=1)
 *   card_clk = module_clk / ((clkcr & 0xff) + 1)   (本工程 clkcr 分频固定 1)
 *
 * 常用值:
 *   400kHz (24M源): src=0 p=1 m=30  -> 24M/2/30 = 400k
 *   24MHz  (24M源): src=0 p=0 m=1   -> 24M
 *   50MHz  (PLL源): src=1 p=0 m=16  -> 800M/16 = 50M  (需 peri0-800M PLL 已开)
 *
 * 注意: 24M 晶振最高只能出 24MHz; 更快必须选 PLL 源(有 PLL 未开风险)。
 *       USB 2.0 实际 ~35MB/s, 24MHz 8-bit ≈ 24MB/s 已接近瓶颈, 故默认 24MHz。
 */
#define EMMC_INIT_CLK_SRC   0
#define EMMC_INIT_CLK_P     1
#define EMMC_INIT_CLK_MREG  29   /* m=30 -> 400kHz */
#define EMMC_DATA_CLK_SRC   0
#define EMMC_DATA_CLK_P     0
#define EMMC_DATA_CLK_MREG  0    /* m=1  -> 24MHz */

/* BGR: bit16=1 释放复位, bit0=1 时钟 pass */
#define SMHC2_BGR_RST_DEASSERT (1u << 16)
#define SMHC2_BGR_GATING_PASS  (1u << 0)

/* ---------- SMHC 控制器寄存器偏移 (mmc_reg_v4p1) ---------- */
#define SMHC_GCTRL     0x00
#define SMHC_CLKCR     0x04
#define SMHC_TIMEOUT   0x08
#define SMHC_WIDTH     0x0c
#define SMHC_BLKSZ     0x10
#define SMHC_BYTCNT    0x14
#define SMHC_CMD       0x18
#define SMHC_ARG       0x1c
#define SMHC_RESP0     0x20
#define SMHC_RESP1     0x24
#define SMHC_RESP2     0x28
#define SMHC_RESP3     0x2c
#define SMHC_IMASK     0x30
#define SMHC_MINT      0x34
#define SMHC_RINT      0x38
#define SMHC_STATUS    0x3c
#define SMHC_FTRGLEVEL 0x40
#define SMHC_FUNCSEL   0x44
#define SMHC_CBCR      0x48
#define SMHC_BBCR      0x4c
#define SMHC_DBGC      0x50
#define SMHC_NTSR      0x5c
#define SMHC_HWRST     0x78
#define SMHC_DMAC      0x80
#define SMHC_FIFO      0x200

/* GCTRL */
#define GCTRL_SOFT_RESET   (1u << 0)
#define GCTRL_FIFO_RESET   (1u << 1)
#define GCTRL_DMA_RESET    (1u << 2)
#define GCTRL_DMA_ENABLE   (1u << 5)
#define GCTRL_ACCESS_AHB   (1u << 31)

/* CLKCR */
#define CLKCR_ENABLE       (1u << 16)
#define CLKCR_DIV_MASK     0xffu

/* CMD */
#define CMD_RESP_EXPIRE    (1u << 6)
#define CMD_LONG_RESPONSE  (1u << 7)
#define CMD_CHK_RESP_CRC   (1u << 8)
#define CMD_DATA_EXPIRE    (1u << 9)
#define CMD_WRITE          (1u << 10)
#define CMD_AUTO_STOP      (1u << 12)
#define CMD_WAIT_PRE_OVER  (1u << 13)
#define CMD_SEND_INIT_SEQ  (1u << 15)
#define CMD_UPCLK_ONLY     (1u << 21)
#define CMD_START          (1u << 31)

/* RINT */
#define RINT_RESP_ERROR    (1u << 1)
#define RINT_COMMAND_DONE  (1u << 2)
#define RINT_DATA_OVER     (1u << 3)
#define RINT_TX_DATA_REQ   (1u << 4)
#define RINT_RX_DATA_REQ   (1u << 5)
#define RINT_RESP_CRC_ERR  (1u << 6)
#define RINT_DATA_CRC_ERR  (1u << 7)
#define RINT_RESP_TIMEOUT  (1u << 8)
#define RINT_DATA_TIMEOUT  (1u << 9)
#define RINT_START_BIT_ERR (1u << 13)
#define RINT_AUTO_CMD_DONE (1u << 14)
#define RINT_END_BIT_ERR   (1u << 15)

#define RINT_ERR_BITS (RINT_RESP_ERROR | RINT_RESP_CRC_ERR | RINT_DATA_CRC_ERR | \
                       RINT_RESP_TIMEOUT | RINT_DATA_TIMEOUT | RINT_START_BIT_ERR | \
                       RINT_END_BIT_ERR)

/* STATUS */
#define STATUS_FIFO_EMPTY     (1u << 2)
#define STATUS_FIFO_FULL      (1u << 3)
#define STATUS_CARD_PRESENT   (1u << 8)
#define STATUS_CARD_DATA_BUSY (1u << 9)
#define STATUS_DATA_FSM_BUSY  (1u << 10)

/* WIDTH */
#define WIDTH_1BIT  0u
#define WIDTH_4BIT  1u
#define WIDTH_8BIT  2u

/* ---------- FEL thunk 接口 ---------- */
/*
 * 内存布局 (主机侧按此约定填):
 *   THUNK_ADDR  0x40000000  <- sunxi-fel write 加载 thunk 二进制
 *   STACK_TOP   0x40070000  <- thunk 自建栈 (向下生长)
 *   PARAM_ADDR  0x4007F000  <- emmc_xfer_param 参数块
 *   DATA_ADDR   0x41000000  <- 待写入的镜像数据 (分段)
 *
 * 流程:
 *   1. fel write 0x40000000 emmc-thunk.bin
 *   2. fel write 0x41000000 image.img 的片段
 *   3. fel write 0x4007F000 param.bin        (按下方结构填, magic=EMMC)
 *   4. fel exec  0x40000000
 *   5. thunk 写入(可选校验)完成后回写 status/written, 跳转到 param->fel_ret_addr
 *      (若为 0 则死循环)
 *   6. 镜像大则回到 2, start_sector 递增
 */
#define THUNK_ADDR   0x40000000u
#define STACK_TOP    0x40070000u
#define PARAM_ADDR   0x4007F000u
#define DATA_ADDR    0x41000000u

#define EMMC_PARAM_MAGIC 0x454D4D43u   /* "EMMC" */

/* flags */
#define EMMC_FLAG_VERIFY        (1u << 0)  /* 写后回读并逐块比对 */
#define EMMC_FLAG_SINGLE_BLOCK  (1u << 1)  /* 强制 CMD24 单块写 (逐扇区) */
#define EMMC_FLAG_BUS8          (1u << 2)  /* 强制 8-bit 总线 */
#define EMMC_FLAG_BUS4          (1u << 3)  /* 强制 4-bit 总线 */
#define EMMC_FLAG_BUS1          (1u << 4)  /* 强制 1-bit 总线 */

struct emmc_xfer_param {
    uint32_t magic;         /* 必须 = EMMC_PARAM_MAGIC */
    uint32_t start_sector;  /* 起始 LBA (512 字节扇区) */
    uint32_t sector_count;  /* 扇区数 */
    uint32_t data_addr;     /* 源数据地址 (DRAM) */
    uint32_t fel_ret_addr;  /* 完成后跳转地址, 0 = 死循环 */
    uint32_t flags;         /* EMMC_FLAG_* */
    /* --- 以下由 thunk 回写 --- */
    uint32_t status;        /* 0 = OK, 负值 = 错误码 */
    uint32_t written;       /* 已写(并校验)扇区数 */
    uint32_t reserved[8];
};

/* thunk 错误码 */
#define EMMC_OK           0
#define EMMC_ERR_PARAM   (-1)
#define EMMC_ERR_INIT    (-2)
#define EMMC_ERR_CMD     (-3)
#define EMMC_ERR_DATA    (-4)
#define EMMC_ERR_TIMEOUT (-5)
#define EMMC_ERR_VERIFY  (-6)
#define EMMC_ERR_BUS     (-7)

#endif /* SUN60IW2_MMC_H */
