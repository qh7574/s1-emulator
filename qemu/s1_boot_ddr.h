/* Boot-only control/status contract observed in real loader2 AE8..B76.
 * An explicit immediate-ack hypothesis, not a DDR PHY/timing simulation. */
#ifndef S1_BOOT_DDR_H
#define S1_BOOT_DDR_H
#include "exec/memory.h"

typedef struct S1BootDDR {
    MemoryRegion controls;
    MemoryRegion status_region;
    uint32_t regs[0x18 / 4];
    uint32_t status;
    bool armed;
} S1BootDDR;

static uint64_t s1_boot_ddr_read(void *opaque, hwaddr offset, unsigned size)
{
    S1BootDDR *s = opaque;
    return s->regs[offset / 4];
}

static void s1_boot_ddr_write(void *opaque, hwaddr offset,
                              uint64_t value, unsigned size)
{
    S1BootDDR *s = opaque;
    s->regs[offset / 4] = value;
    if (offset == 0x10) {
        if (value == 0x101100ef && !s->armed) {
            s->armed = true;
            s->status = 0xef;
        } else if (s->armed && value == 0x1011006f) {
            s->status = 0x6f;
        } else if (s->armed && value == 0x1011008f) {
            /* L2 body first clears mask 0x360 before requesting it. */
            s->status = 0x8f;
        } else if (s->armed && value == 0x101103ef) {
            /* Body 0x7b1012d4 requests mask 0x360, then polls all bits
             * at 0x7c015210. Preserve the acknowledged prefix bits. */
            s->status = 0x3ef;
        } else if (s->armed && value == 0x101100ef &&
                   s->regs[0x08 / 4] == 0x00010d01) {
            s->status = 0xef;
        } else {
            s->status = 0;
        }
        fprintf(stderr, "s1boot: ddr control=%08x status=%08x mode=%08x\n",
                s->regs[0x10 / 4], s->status, s->regs[0x08 / 4]);
    }
}

static uint64_t s1_boot_ddr_status_read(void *opaque, hwaddr offset, unsigned size)
{
    return ((S1BootDDR *)opaque)->status;
}

static void s1_boot_ddr_status_write(void *opaque, hwaddr offset,
                                     uint64_t value, unsigned size)
{
    /* Status is read-only; no debug or guest write can force completion. */
}

static const MemoryRegionOps s1_boot_ddr_ops = {
    .read = s1_boot_ddr_read,
    .write = s1_boot_ddr_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid.min_access_size = 4,
    .valid.max_access_size = 4,
};
static const MemoryRegionOps s1_boot_ddr_status_ops = {
    .read = s1_boot_ddr_status_read,
    .write = s1_boot_ddr_status_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid.min_access_size = 4,
    .valid.max_access_size = 4,
};

static void s1_boot_ddr_init(S1BootDDR *s, Object *owner, MemoryRegion *sysmem)
{
    memory_region_init_io(&s->controls, owner, &s1_boot_ddr_ops, s,
                          "s1-boot.ddr-controls", 0x18);
    memory_region_add_subregion(sysmem, 0x7c015000, &s->controls);
    memory_region_init_io(&s->status_region, owner, &s1_boot_ddr_status_ops, s,
                          "s1-boot.ddr-status", 4);
    memory_region_add_subregion(sysmem, 0x7c015210, &s->status_region);
}
#endif
