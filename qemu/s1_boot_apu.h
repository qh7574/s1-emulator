/* S1 stock-firmware APU bootstrap fixture.
 * Supplies the boot mailbox and shared ABI observed in the ARM driver.
 * DSP instructions and APU algorithms are outside this fixture.
 */
#ifndef S1_BOOT_APU_H
#define S1_BOOT_APU_H

#include "exec/address-spaces.h"
#include "qemu/bswap.h"

typedef struct S1BootAPU {
    void (*reset_observer)(void *opaque);
    void *reset_opaque;
    MemoryRegion controls;
    MemoryRegion mailbox;
    uint32_t regs[0x100 / 4];
    uint32_t ready;
    uint32_t configured;
    uint32_t parameters;
} S1BootAPU;

static void s1_apu_store(hwaddr address, uint32_t value, unsigned size)
{
    uint32_t encoded = cpu_to_le32(value);
    address_space_write(&address_space_memory, address,
                        MEMTXATTRS_UNSPECIFIED, &encoded, size);
}

static bool s1_apu_stock_code_loaded(void)
{
    uint8_t code[0x10000];
    g_autofree char *hash = NULL;

    if (address_space_read(&address_space_memory, 0x7b020000,
                           MEMTXATTRS_UNSPECIFIED, code, sizeof(code)) != MEMTX_OK) {
        return false;
    }
    hash = g_compute_checksum_for_data(G_CHECKSUM_SHA256, code, sizeof(code));
    return g_str_equal(hash,
        "14320a9f0d89a641788055d6bdbdc2a944561f96219ba02fa6e6b9cb99a6ea99");
}

static uint64_t s1_apu_control_read(void *opaque, hwaddr offset, unsigned size)
{
    S1BootAPU *s = opaque;
    return s->regs[offset / 4];
}

static void s1_apu_control_write(void *opaque, hwaddr offset,
                                 uint64_t value, unsigned size)
{
    S1BootAPU *s = opaque;
    uint32_t previous = s->regs[offset / 4];

    s->regs[offset / 4] = value;
    if (offset != 0x1c) {
        return;
    }
    if (value & 8) {
        if (s->reset_observer) {
            s->reset_observer(s->reset_opaque);
        }
        s->ready = 0;
        s->configured = 0;
        s->parameters = 0;
    } else if ((previous & 8) && (value & 0x0e) == 6 &&
               s->regs[0x78 / 4] == 0x1000 && s1_apu_stock_code_loaded()) {
        s->ready = 1;
        fprintf(stderr, "s1apu: bootstrap-fixture ready, verified stock code\n");
    }
}

static uint64_t s1_apu_mailbox_read(void *opaque, hwaddr offset, unsigned size)
{
    S1BootAPU *s = opaque;

    switch (offset) {
    case 0: return s->ready;
    case 4: return s->configured;
    case 8: return s->parameters;
    default: return 0;
    }
}

static void s1_apu_mailbox_write(void *opaque, hwaddr offset,
                                 uint64_t value, unsigned size)
{
    S1BootAPU *s = opaque;
    const hwaddr shared = 0x7b010000;
    const struct {
        unsigned offset;
        uint32_t value;
    } signatures[] = {
        { 0x148, 0x1234 }, { 0x31f0, 0x5678 },
        { 0x40d0, 0x9012 }, { 0x4358, 0x3456 },
        { 0x450c, 0x7890 }, { 0x5f90, 0x5678 },
    };
    unsigned i;

    switch (offset) {
    case 0:
        s->ready = value;
        break;
    case 4:
        s->configured = value;
        break;
    case 8:
        s->parameters = value;
        if (!s->ready || value != 0x7b00a000 || s->configured) {
            break;
        }
        s1_apu_store(value + 0x58, (shared - 0x7b000000) / 2, 4);
        s1_apu_store(value + 0x6c, 0x1234, 2);
        for (i = 0; i < ARRAY_SIZE(signatures); i++) {
            s1_apu_store(shared + signatures[i].offset, signatures[i].value, 4);
        }
        s->configured = 1;
        fprintf(stderr, "s1apu: bootstrap-fixture shared ABI published\n");
        break;
    }
}

static const MemoryRegionOps s1_apu_control_ops = {
    .read = s1_apu_control_read,
    .write = s1_apu_control_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid.min_access_size = 4,
    .valid.max_access_size = 4,
};

static const MemoryRegionOps s1_apu_mailbox_ops = {
    .read = s1_apu_mailbox_read,
    .write = s1_apu_mailbox_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid.min_access_size = 4,
    .valid.max_access_size = 4,
};

static void s1_boot_apu_init(S1BootAPU *s, Object *owner, MemoryRegion *sysmem)
{
    memory_region_init_io(&s->controls, owner, &s1_apu_control_ops, s,
                          "s1-apu.bootstrap-controls", 0x100);
    memory_region_add_subregion_overlap(sysmem, 0x7c140700, &s->controls, 10);
    memory_region_init_io(&s->mailbox, owner, &s1_apu_mailbox_ops, s,
                          "s1-apu.bootstrap-mailbox", 12);
    memory_region_add_subregion_overlap(sysmem, 0x7b000400, &s->mailbox, 10);
}
#endif
