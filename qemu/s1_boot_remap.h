/* Minimal S1 boot remap, recovered from the real L1/L2 write sequences.
 * This header is included by the patched s5-rtos machine only. */
#ifndef S1_BOOT_REMAP_H
#define S1_BOOT_REMAP_H

#include "exec/memory.h"

typedef struct S1BootRemap {
    MemoryRegion regs;
    MemoryRegion sram_alias;
    uint32_t value;
} S1BootRemap;

static uint64_t s1_boot_remap_read(void *opaque, hwaddr offset, unsigned size)
{
    S1BootRemap *s = opaque;
    return s->value;
}

static void s1_boot_remap_write(void *opaque, hwaddr offset,
                                uint64_t value, unsigned size)
{
    S1BootRemap *s = opaque;
    s->value = value;
    switch (s->value & 0xfff) {
    case 0x102:
        memory_region_set_enabled(&s->sram_alias, true);
        break;
    case 0x116:
        memory_region_set_enabled(&s->sram_alias, false);
        break;
    default:
        break;
    }
    fprintf(stderr, "s1boot: remap=%08x\n", s->value);
}

static const MemoryRegionOps s1_boot_remap_ops = {
    .read = s1_boot_remap_read,
    .write = s1_boot_remap_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid.min_access_size = 4,
    .valid.max_access_size = 4,
};

static void s1_boot_remap_init(S1BootRemap *s, Object *owner,
                                MemoryRegion *sysmem, MemoryRegion *pool_sram)
{
    /* Preserve the original DRAM backing under a disabled, higher priority
     * alias. L1 writes 0x102 to execute staged L2 at zero; L2 writes 0x116
     * to restore DRAM before loading L3. No bytes are copied or invented. */
    memory_region_init_alias(&s->sram_alias, owner, "s1-boot.sram-low-alias",
                             pool_sram, 0, 0x4000);
    memory_region_set_enabled(&s->sram_alias, false);
    memory_region_add_subregion_overlap(sysmem, 0, &s->sram_alias, 1);
    memory_region_init_io(&s->regs, owner, &s1_boot_remap_ops, s,
                          "s1-boot.remap", 4);
    memory_region_add_subregion(sysmem, 0x7c148000, &s->regs);
}
#endif
