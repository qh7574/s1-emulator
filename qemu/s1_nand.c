/*
 * Panasonic S1 (DC-S1 / MC892) NAND flash controller - research model.
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The S1 RTOS image (03_program) drives a NAND controller whose register
 * file is identical in shape to the S5 (pvc03v) one used by Luminol: a
 * 4 KiB MMIO window at 0x70021000 with
 *
 *   +0x00 control           +0x02 transfer size (0x200 / 0x208)
 *   +0x04 command (16-bit, self clearing)
 *   +0x06 status: bit0 ready, bit4 data valid (driver arms it)
 *   +0x08/+0x09 command result: chip ID bytes / status byte
 *   +0x0e channel + interrupt mask
 *   +0x10/+0x18 timing      +0x12/+0x13 column
 *   +0x14..+0x16 page row   +0x1c/+0x1d 16-bit data port
 *   +0x22 R/B + event bits  +0x30/+0x40 channel control (bit4 = FIFO flush)
 *   +0x42 error (bit8)      +0x58 scratch
 *
 * Evidence for this mapping is in notes/s1-qemu-firmware.md (the disassembly
 * of 03_program 0x2644C2 / 0x26408C / 0x264772 / 0x265230 / 0x26B960).
 *
 * Safety for real hardware: the backing store is read-only unless
 * S1_NAND_ALLOW_WRITE=1.  Program and erase commands are acknowledged and
 * ignored otherwise, exactly like the S5 reference model.
 *
 * Environment:
 *   S1_NAND=1              instantiate the device (machines gate on this)
 *   S1_NAND_IMAGE=<file>   preload the backing store from a raw NAND dump
 *   S1_NAND_MB=<n>         backing store size in MiB (default 132)
 *   S1_NAND_ID=<hex>       fabricated chip ID, default 98aa (Toshiba, 2 KiB)
 *   S1_NAND_ALLOW_WRITE=1  enable program/erase
 *   S1_NAND_TRACE=1        log every MMIO access with the accessing PC
 *   S1_NAND_DUMP=<n>       log the first n bytes leaving the data port
 *   S1_NAND_BOOT=1         boot-loader1 compatibility mode; by default, the
 *                          observed PC-window rule handles row bit 6
 *   S1_NAND_FORCE_PHYSICAL_ROWS=1  always honor READ PAGE row bit 6, independent
 *                          of guest PC (for custom/relocated firmware probes)
 */
#include "qemu/osdep.h"
#include "qemu/log.h"
#include "qemu/module.h"
#include "qemu/units.h"
#include "qemu/error-report.h"
#include "qapi/error.h"
#include "hw/sysbus.h"
#include "hw/core/cpu.h"
#include "hw/qdev-properties.h"
#include "exec/address-spaces.h"

#define S1_NAND_PAGE_SIZE   2112
#define S1_NAND_PAGE_DATA   2048
#define S1_NAND_QUARTER     520   /* 512 data + 8 spare */
#define S1_NAND_FIFO        64
#define S1_NAND_MAX_MB      1024

typedef struct S1NandState {
    SysBusDevice parent_obj;
    MemoryRegion iomem;
    MemoryRegion flash;

    uint8_t regs[0x1000];
    uint8_t id_lo, id_hi;

    uint16_t col;
    uint32_t page;
    /* latched page + quarter of the current read stream: 0x38e selects them
     * from +0x12/+0x14, 0x700 advances the quarter inside the same page */
    uint32_t page_sel;
    unsigned q_sel;
    bool boot_loader1;
    bool force_physical_rows;

    /* data port stream: one 512+8 quarter at a time, in command order */
    uint64_t fifo[S1_NAND_FIFO];
    unsigned fifo_head, fifo_tail, fifo_count;
    uint64_t blk_off;
    unsigned blk_pos;
    bool meta_active;
    unsigned meta_pos;
    bool blk_active;

    /* program path */
    bool writable;
    bool wr_active;
    uint32_t wr_pos;
    uint8_t wr_buf[S1_NAND_QUARTER * 4];
    bool status_fail;

    bool trace;
    bool strict;
    /* byte level data-port dump: S1_NAND_DUMP=<n> bytes */
    unsigned dump_left;
    uint64_t dump_seq;
    uint64_t flash_len;
    uint8_t *flash_ptr;

    /* command counters (parsed by the L3 safety suite) */
    unsigned n_id, n_page, n_status, n_prog, n_erase, n_unknown;
} S1NandState;

#define TYPE_S1_NAND "s1-nand"
OBJECT_DECLARE_SIMPLE_TYPE(S1NandState, S1_NAND)

static bool s1_nand_env_flag(const char *name)
{
    const char *v = getenv(name);

    return v && strcmp(v, "0") != 0;
}

static void s1_nand_emit(const char *fmt, ...) G_GNUC_PRINTF(1, 2);

static void s1_nand_emit(const char *fmt, ...)
{
    va_list ap;

    va_start(ap, fmt);
    fprintf(stderr, "s1nand: ");
    vfprintf(stderr, fmt, ap);
    fprintf(stderr, "\n");
    va_end(ap);
}

static inline uint8_t s1_nand_flash_byte(S1NandState *s, uint64_t off)
{
    if (off >= s->flash_len) {
        return 0xff;        /* erased-flash semantics past our dump */
    }
    return s->flash_ptr[off];
}

static void s1_nand_fifo_clear(S1NandState *s)
{
    memset(s->fifo, 0, sizeof(s->fifo));
    s->fifo_head = s->fifo_tail = s->fifo_count = 0;
    s->blk_active = false;
    s->meta_active = false;
    s->meta_pos = 0;
    s->blk_pos = 0;
    s->blk_off = 0;
}

static void s1_nand_fifo_push(S1NandState *s, uint64_t off)
{
    if (s->fifo_count >= S1_NAND_FIFO) {
        return;
    }
    s->fifo[s->fifo_tail] = off;
    s->fifo_tail = (s->fifo_tail + 1) % S1_NAND_FIFO;
    s->fifo_count++;
}

static void s1_nand_end_block(S1NandState *s)
{
    s->blk_active = false;
    s->meta_active = false;
    s->meta_pos = 0;
    s->blk_pos = 0;
}

/* The 2080-byte program stream is packed as 4 x (512 data + 8 spare); each
 * quarter lands at 0, 534, 1060, 1586 inside the 2112-byte page, with the
 * BCH tail in the remaining bytes.  Same layout as the S5 die image. */
static const uint32_t s1_nand_qoff[4] = { 0, 534, 1060, 1586 };

static uint32_t s1_nand_col_to_block(uint16_t col)
{
    switch (col) {
    case 534:
        return 1;
    case 1060:
        return 2;
    case 1586:
        return 3;
    default:
        return 0;
    }
}

static void s1_nand_wr_reset(S1NandState *s)
{
    memset(s->wr_buf, 0xff, sizeof(s->wr_buf));
    s->wr_pos = 0;
    s->wr_active = false;
}

static void s1_nand_commit_page(S1NandState *s)
{
    uint8_t *flash = memory_region_get_ram_ptr(&s->flash);
    uint64_t base = (uint64_t)s->page * S1_NAND_PAGE_SIZE;
    unsigned q, i;

    s->status_fail = false;
    s->n_prog++;
    if (!s->writable) {
        s1_nand_emit("PROGRAM page=%u ignored (read-only model)",
                     s->page);
        return;
    }
    if (base + S1_NAND_PAGE_SIZE > s->flash_len) {
        s->status_fail = true;
        s1_nand_emit("PROGRAM page=%u out of range", s->page);
        return;
    }
    for (q = 0; q < 4; q++) {
        uint32_t src = q * S1_NAND_QUARTER;
        uint8_t *dst = flash + base + s1_nand_qoff[q];

        /* Programming can only clear bits.  Unwritten bytes (including the
         * remainder of a short transfer) keep their previous contents; only
         * a block erase may restore them to 0xff.  Leave the BCH tail alone. */
        for (i = 0; i < S1_NAND_QUARTER && src + i < s->wr_pos; i++) {
            dst[i] &= s->wr_buf[src + i];
        }
    }
    s1_nand_emit("PROGRAM page=%u bytes=%u", s->page, s->wr_pos);
}

static void s1_nand_erase_block(S1NandState *s)
{
    uint8_t *flash = memory_region_get_ram_ptr(&s->flash);
    uint64_t base = (uint64_t)(s->page & ~63u) * S1_NAND_PAGE_SIZE;
    uint64_t len = 64ULL * S1_NAND_PAGE_SIZE;
    uint8_t bad;

    s->status_fail = false;
    s->n_erase++;
    if (!s->writable) {
        s1_nand_emit("ERASE page=%u ignored (read-only model)",
                     s->page & ~63u);
        return;
    }
    if (base + len > s->flash_len) {
        s->status_fail = true;
        s1_nand_emit("ERASE page=%u out of range", s->page & ~63u);
        return;
    }
    bad = flash[base + 512];
    memset(flash + base, 0xff, len);
    if (bad == 0x00) {
        flash[base + 512] = bad;     /* keep factory bad-block marker */
    }
    s1_nand_emit("ERASE block page=%u..%u", s->page & ~63u,
                 (s->page & ~63u) + 63);
}

static uint64_t s1_nand_access_pc(void)
{
    CPUState *cs = current_cpu;

    return cs && cs->cc && cs->cc->get_pc ? cs->cc->get_pc(cs) : 0;
}

static void s1_nand_trace_access(const char *dir, hwaddr offset,
                                 uint64_t value, unsigned size)
{
    CPUState *cs = current_cpu;
    uint64_t pc = s1_nand_access_pc();
    fprintf(stderr, "s1nand: %s off=0x%03x size=%u val=0x%x cpu=%d pc=0x%llx\n",
            dir, (unsigned)offset, size, (unsigned)value,
            cs ? (int)cs->cpu_index : -1, (unsigned long long)pc);
}

static void s1_nand_dump_byte(S1NandState *s, unsigned pos, uint8_t b)
{
    s1_nand_emit("DATA seq=%llu page=%u q=0x%x pos=%u val=0x%02x",
                 (unsigned long long)s->dump_seq,
                 (unsigned)(s->blk_off / S1_NAND_PAGE_SIZE),
                 (unsigned)(s->blk_off % S1_NAND_PAGE_SIZE), pos, b);
    s->dump_seq++;
    s->dump_left--;
}

static uint64_t s1_nand_read(void *opaque, hwaddr offset, unsigned size)
{
    S1NandState *s = opaque;
    uint32_t v = 0;
    unsigned i;

    if (offset + size > 0x1000) {
        return 0;
    }

    if (offset == 0x1c || offset == 0x1d) {
        for (i = 0; i < size; i++) {
            uint8_t b = 0xff;

            if (!s->blk_active) {
                if (s->fifo_count == 0) {
                    v |= (uint32_t)b << (8 * i);
                    continue;
                }
                s->blk_off = s->fifo[s->fifo_head];
                s->fifo_head = (s->fifo_head + 1) % S1_NAND_FIFO;
                s->fifo_count--;
                s->blk_pos = 0;
                s->meta_active = false;
                s->meta_pos = 0;
                s->blk_active = true;
                if (s->trace) {
                    s1_nand_emit("BLOCK page=%u q=0x%x",
                                 (unsigned)(s->blk_off / S1_NAND_PAGE_SIZE),
                                 (unsigned)(s->blk_off % S1_NAND_PAGE_SIZE));
                }
            }
            if (s->meta_active) {
                uint64_t p = s->blk_off + 512 + s->meta_pos;

                b = s1_nand_flash_byte(s, p);
                if (s->meta_pos == 0 && s->trace) {
                    s1_nand_emit("SPARE quarter=0x%llx page=%u b0=0x%02x",
                                 (unsigned long long)s->blk_off,
                                 (unsigned)(s->blk_off / S1_NAND_PAGE_SIZE), b);
                }
                /* BCH tail after data blocks 1..3 is not exposed by the
                 * controller's 520-byte stream; see the S5 model notes. */
                if (s->meta_pos == 7 &&
                    (s->blk_off % S1_NAND_PAGE_SIZE) != 0) {
                    b = 0xff;
                }
                s->meta_pos++;
                if (s->dump_left) {
                    s1_nand_dump_byte(s, 512 + s->meta_pos - 1, b);
                }
                if (s->meta_pos >= 8) {
                    s1_nand_end_block(s);
                }
            } else {
                b = s1_nand_flash_byte(s, s->blk_off + s->blk_pos);
                if (s->dump_left) {
                    s1_nand_dump_byte(s, s->blk_pos, b);
                }
                s->blk_pos++;
                if (s->blk_pos >= 512) {
                    s->meta_active = true;
                    s->meta_pos = 0;
                }
            }
            v |= (uint32_t)b << (8 * i);
        }
        return v;
    }

    for (i = 0; i < size; i++) {
        hwaddr a = offset + i;
        uint8_t b;

        switch (a) {
        case 0x04:
        case 0x05:
            b = 0;                  /* command register: idle when read */
            break;
        case 0x06:
            b = s->regs[0x06] | 1;  /* bit0 ready, bit4 armed by the driver */
            break;
        case 0x08:
            b = s->regs[0x08];
            break;
        case 0x09:
            b = s->regs[0x09];
            break;
        case 0x22:
            b = 0x0f;               /* R/B# ready + event bits */
            break;
        case 0x23:
            b = 0;
            break;
        case 0x30:
        case 0x40:
            /* Boot-load mode only: loader1 does a pre-indexed read-modify-
             * write of +0x40 (0x63A: ldrh r1,[r0,#0x40]!; orr #1; strh) and
             * would replay the 0x10 flush arm into the register, wiping the
             * FIFO it just filled.  The RTOS driver relies on the sticky
             * read-back, so keep it there. */
            b = s->boot_loader1 ? (s->regs[a] & ~0x10) : s->regs[a];
            break;
        case 0x31:
        case 0x41:
            b = 0;                  /* never busy: transfers are instant */
            break;
        case 0x42:
            b = 0;
            break;
        case 0x43:
            b = s->status_fail ? 1 : 0;   /* error bit sits in bit 8 */
            break;
        case 0x6c:
            b = 1;                  /* capability: one channel */
            break;
        case 0x6d:
            b = 0;
            break;
        default:
            b = s->regs[a];
            break;
        }
        v |= (uint32_t)b << (8 * i);
    }

    if (s->trace && offset != 0x1c && offset != 0x1d) {
        s1_nand_trace_access("R", offset, v, size);
    }
    return v;
}

static void s1_nand_write(void *opaque, hwaddr offset,
                          uint64_t value, unsigned size)
{
    S1NandState *s = opaque;
    unsigned i;

    if (offset + size > 0x1000) {
        return;
    }

    if (s->trace && offset != 0x1c && offset != 0x1d) {
        s1_nand_trace_access("W", offset, value, size);
    }

    if (offset == 0x1c || offset == 0x1d) {
        if (!s->wr_active) {
            s1_nand_wr_reset(s);
            s->wr_active = true;
        }
        for (i = 0; i < size; i++) {
            uint8_t b = (value >> (8 * i)) & 0xff;

            if (s->wr_pos < sizeof(s->wr_buf)) {
                s->wr_buf[s->wr_pos++] = b;
            }
        }
        return;
    }

    /* FIFO flush bit lives in the low byte of +0x30 / +0x40. */
    for (i = 0; i < size; i++) {
        hwaddr a = offset + i;

        if ((a == 0x30 || a == 0x40) &&
            (((value >> (8 * i)) & 0xff) & 0x10)) {
            s1_nand_fifo_clear(s);
        }
    }

    /* Address fields: +0x12 column, +0x14..+0x16 page row. */
    for (i = 0; i < size; i++) {
        hwaddr a = offset + i;
        uint8_t b = (value >> (8 * i)) & 0xff;

        if (a >= 0x12 && a <= 0x17) {
            s1_nand_wr_reset(s);    /* new address invalidates a half page */
            s->regs[a] = b;
        }
    }
    if (offset <= 0x17 && offset + size > 0x12) {
        s->col = s->regs[0x12] | ((uint16_t)s->regs[0x13] << 8);
        s->page = s->regs[0x14] | ((uint32_t)s->regs[0x15] << 8) |
                  ((uint32_t)s->regs[0x16] << 16);
    }

    if (offset <= 0x05 && offset + size > 0x04) {
        uint32_t cmd;

        if (offset == 0x04) {
            cmd = value & 0xffff;
        } else if (offset == 0x05) {
            cmd = (value & 0xff) << 8;
        } else {
            cmd = (value >> 8) & 0xffff;      /* 4-byte write at 0x02 */
        }

        if ((cmd & 0x38e) == 0x38e) {
            uint32_t page = s->page & 0xffffff;

            /* Preserve the existing loader1 PC-window compatibility by default.
             * Custom/relocated guests can explicitly request literal physical
             * row semantics without changing the legacy boot path. */
            if (s->boot_loader1 && !s->force_physical_rows) {
                uint64_t pc = s1_nand_access_pc();
                bool physical_row = (pc >= 0x59d2 && pc < 0x5f58) ||
                                    (pc >= 0x263fd0 && pc < 0x26c200);

                if (!physical_row) {
                    page &= ~0x40u;
                }
            }

            s->page_sel = page;
            s->q_sel = s1_nand_col_to_block(s->col);
            /* Preserve unread transfers across page boundaries.  Loader1
             * queues four quarters, then issues the next page before draining
             * the oldest data.  Explicit +0x30/+0x40 bit4 flushes reset this
             * queue; a page-read command must not discard that prefetch. */
            s1_nand_fifo_push(s, (uint64_t)page * S1_NAND_PAGE_SIZE +
                                 s1_nand_qoff[s->q_sel]);
            s->regs[0x06] |= 0x10;
            s->n_page++;
            if ((s->n_page % 64) == 0) {
                s1_nand_emit("counters read_id=%u read_page=%u status=%u "
                             "program=%u erase=%u unknown=%u",
                             s->n_id, s->n_page, s->n_status, s->n_prog,
                             s->n_erase, s->n_unknown);
            }
            s1_nand_emit("READ PAGE page=%u col=%u quarter=%u", page,
                         s->col, s->q_sel);
        } else if (cmd == 0x700) {
            /* next 512-byte quarter inside the latched page */
            if (s->q_sel < 3) {
                s->q_sel++;
            }
            s1_nand_fifo_push(s, (uint64_t)s->page_sel * S1_NAND_PAGE_SIZE +
                                 s1_nand_qoff[s->q_sel]);
            s->regs[0x06] |= 0x10;
        } else if (cmd == 0x8006) {
            s->regs[0x08] = s->id_lo;
            s->regs[0x09] = s->id_hi;
            s->n_id++;
            s1_nand_emit("READ ID -> 0x%02x 0x%02x", s->id_lo, s->id_hi);
        } else if (cmd == 0x8002) {
            if (s->wr_active || s->wr_pos) {
                s1_nand_commit_page(s);
                s1_nand_wr_reset(s);
            }
            s->regs[0x08] = 0xc0 | (s->status_fail ? 1 : 0);
            s->regs[0x09] = 0x00;
            s->n_status++;
            s1_nand_emit("READ STATUS -> 0x%02x", s->regs[0x08]);
        } else if ((cmd & 0x7800) == 0x7800) {
            if (s->wr_active || s->wr_pos) {
                s1_nand_commit_page(s);
                s1_nand_wr_reset(s);
            }
        } else if ((cmd & 0x780e) == 0x680e) {
            if (s->wr_pos == 0) {
                s1_nand_wr_reset(s);
            }
            s->wr_active = true;
        } else if ((cmd & 0x1ce) == 0x182) {
            s1_nand_erase_block(s);
            s1_nand_wr_reset(s);
        } else if (cmd == 0x100) {
            /* A reset aborts an uncommitted program in either stream mode. */
            s1_nand_wr_reset(s);
            /* Loader1 uses this before every queued quarter, including while
             * older quarters are still unread.  Keep RTOS behaviour unchanged;
             * boot streams are reset only by explicit channel FIFO flushes. */
            if (!s->boot_loader1) {
                s1_nand_fifo_clear(s);
            }
            s->status_fail = false;
        } else if (cmd != 0x102) {
            s->n_unknown++;
            if (s->strict) {
                s->status_fail = true;
                s1_nand_emit("STRICT: unknown command 0x%04x page=%u col=%u",
                             cmd, s->page, s->col);
            } else if (s->trace) {
                s1_nand_emit("unhandled command 0x%04x page=%u col=%u",
                             cmd, s->page, s->col);
            }
        }
        return;
    }

    for (i = 0; i < size; i++) {
        hwaddr a = offset + i;

        if (a == 0x04 || a == 0x05) {
            continue;               /* command register self-clears */
        }
        s->regs[a] = (value >> (8 * i)) & 0xff;
    }
}

static const MemoryRegionOps s1_nand_ops = {
    .read = s1_nand_read,
    .write = s1_nand_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 1, .max_access_size = 4 },
};

static void s1_nand_realize(DeviceState *dev, Error **errp)
{
    S1NandState *s = S1_NAND(dev);
    SysBusDevice *sbd = SYS_BUS_DEVICE(dev);
    const char *env;
    uint64_t size_mb = 132;
    uint8_t *flash;

    s->id_lo = 0x98;
    s->id_hi = 0xaa;
    env = getenv("S1_NAND_ID");
    if (env && strlen(env) >= 4) {
        s->id_lo = (strtoul(env, NULL, 16) >> 8) & 0xff;
        s->id_hi = strtoul(env, NULL, 16) & 0xff;
    }
    env = getenv("S1_NAND_MB");
    if (env) {
        size_mb = strtoul(env, NULL, 0);
    }
    size_mb = MAX(1, MIN(size_mb, (uint64_t)S1_NAND_MAX_MB));
    s->flash_len = size_mb * MiB;
    s->writable = s1_nand_env_flag("S1_NAND_ALLOW_WRITE");
    s->trace = s1_nand_env_flag("S1_NAND_TRACE");
    s->strict = s1_nand_env_flag("S1_NAND_STRICT");
    s->boot_loader1 = s1_nand_env_flag("S1_NAND_BOOT");
    s->force_physical_rows = s1_nand_env_flag("S1_NAND_FORCE_PHYSICAL_ROWS");
    env = getenv("S1_NAND_DUMP");
    if (env) {
        s->dump_left = strtoul(env, NULL, 0);
    }

    memory_region_init_io(&s->iomem, OBJECT(s), &s1_nand_ops, s,
                          "s1-nand", 0x1000);
    sysbus_init_mmio(sbd, &s->iomem);

    {
        Error *local_err = NULL;

        memory_region_init_ram_nomigrate(&s->flash, OBJECT(s),
                                         "s1-nand.flash", s->flash_len,
                                         &local_err);
        if (local_err) {
            error_propagate(errp, local_err);
            return;
        }
    }
    flash = memory_region_get_ram_ptr(&s->flash);
    s->flash_ptr = flash;
    memset(flash, 0xff, s->flash_len);

    env = getenv("S1_NAND_IMAGE");
    if (env && env[0]) {
        gchar *contents = NULL;
        gsize len = 0;

        if (g_file_get_contents(env, &contents, &len, NULL)) {
            memcpy(flash, contents, MIN((gsize)s->flash_len, len));
            g_free(contents);
            s1_nand_emit("backing preloaded from %s (%u of %u bytes)",
                         env, (unsigned)MIN((gsize)s->flash_len, len),
                         (unsigned)s->flash_len);
        } else {
            warn_report("s1-nand: cannot read %s, staying erased", env);
        }
    }

    /* Expose the backing store above 4 GiB for dumps (same trick as S5). */
    memory_region_add_subregion_overlap(get_system_memory(), 0x100000000ULL,
                                        &s->flash, -100);

    s1_nand_wr_reset(s);
    s1_nand_fifo_clear(s);
    s1_nand_emit("model at 0x70021000: id=0x%02x%02x size=%u MiB %s",
                 s->id_lo, s->id_hi, (unsigned)size_mb,
                 s->writable ? "WRITABLE" : "read-only");
}

static void s1_nand_class_init(ObjectClass *klass, void *data)
{
    DeviceClass *dc = DEVICE_CLASS(klass);

    dc->desc = "Panasonic S1 NAND flash controller (research)";
    dc->realize = s1_nand_realize;
}

static const TypeInfo s1_nand_info = {
    .name = TYPE_S1_NAND,
    .parent = TYPE_SYS_BUS_DEVICE,
    .instance_size = sizeof(S1NandState),
    .class_init = s1_nand_class_init,
};

static void s1_nand_register_types(void)
{
    type_register_static(&s1_nand_info);
}

type_init(s1_nand_register_types)
