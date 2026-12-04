/* Explicit S1 APU runtime handshake bench fixture, not DSP execution.
 * ARM driver 4c3b7c requests via shared+31ee; 4c5640 polls shared+54f0.
 * The synthetic response latency is not a measured hardware timing.
 */
#ifndef S1_APU_RUNTIME_FIXTURE_H
#define S1_APU_RUNTIME_FIXTURE_H
#include "qemu/timer.h"

typedef struct S1APURuntimeFixture {
    MemoryRegion request_region;
    QEMUTimer *timer;
    S1BootAPU *boot;
    uint16_t request;
    bool enabled;
    bool output_present; /* Explicit synthetic nonzero samples, not DSP data. */
    bool armed;
    uint64_t requests, responses, rejected;
} S1APURuntimeFixture;

static bool s1_apu_runtime_identity_valid(S1APURuntimeFixture *s)
{
    uint8_t data[4];
    const hwaddr addresses[] = {0x7b00a058, 0x7b010148, 0x7b0131f0,
                               0x7b0140d0, 0x7b014358, 0x7b01450c,
                               0x7b015f90};
    const uint32_t expected[] = {0x8000, 0x1234, 0x5678, 0x9012,
                                 0x3456, 0x7890, 0x5678};
    unsigned i;
    if ((s->boot->regs[0x1c / 4] & 0x0e) != 6 ||
        s->boot->regs[0x78 / 4] != 0x1000 ||
        !s1_apu_stock_code_loaded()) {
        return false;
    }
    for (i = 0; i < ARRAY_SIZE(addresses); i++) {
        if (address_space_read(&address_space_memory, addresses[i],
                MEMTXATTRS_UNSPECIFIED, data, sizeof(data)) != MEMTX_OK ||
            ldl_le_p(data) != expected[i]) {
            return false;
        }
    }
    return true;
}

static void s1_apu_runtime_respond(void *opaque)
{
    S1APURuntimeFixture *s = opaque;
    s->armed = false;
    if (s->request != 1 || !s1_apu_runtime_identity_valid(s)) {
        s->rejected++;
        return;
    }
    /* Original 4c57f6 reads these three words; 3baa8e checks whether
     * both these and the software samples remain zero. Their physical
     * meaning and normal values are unverified. A separately opted-in
     * bench stimulus supplies the minimal nonzero sample, not telemetry
     * calculated by executing the stock APU program. */
    if (s->output_present) {
        for (unsigned i = 0; i < 3; i++) {
            s1_apu_store(0x7b0159b4 + 4 * i, 1, 4);
        }
        fprintf(stderr, "s1apu-output-present-fixture: synthetic samples 1,1,1\n");
    }
    s1_apu_store(0x7b0154f0, 1, 2);
    s->responses++;
    fprintf(stderr, "s1apu-runtime-fixture: synthetic shared status response\n");
}

static void s1_apu_runtime_reset(void *opaque)
{
    S1APURuntimeFixture *s = opaque;
    timer_del(s->timer);
    s->armed = false;
    s->request = 0;
    if (s->responses) {
        s1_apu_store(0x7b0154f0, 0, 2);
        if (s->output_present) {
            for (unsigned i = 0; i < 3; i++) {
                s1_apu_store(0x7b0159b4 + 4 * i, 0, 4);
            }
        }
    }
}

static uint64_t s1_apu_runtime_request_read(void *opaque, hwaddr offset,
                                           unsigned size)
{
    S1APURuntimeFixture *s = opaque;
    return (s->request >> (offset * 8)) & (size == 1 ? 0xff : 0xffff);
}

static void s1_apu_runtime_request_write(void *opaque, hwaddr offset,
                                        uint64_t value, unsigned size)
{
    S1APURuntimeFixture *s = opaque;
    uint32_t mask = (size == 1 ? 0xff : 0xffff) << (offset * 8);
    s->request = (s->request & ~mask) | ((value << (offset * 8)) & mask);
    if (s->request != 1 || s->armed) {
        return;
    }
    s->requests++;
    if (!s1_apu_runtime_identity_valid(s)) {
        s->rejected++;
        return;
    }
    s->armed = true;
    timer_mod(s->timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
}

static const MemoryRegionOps s1_apu_runtime_request_ops = {
    .read = s1_apu_runtime_request_read,
    .write = s1_apu_runtime_request_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid.min_access_size = 1,
    .valid.max_access_size = 2,
};

static void s1_apu_runtime_fixture_init(S1APURuntimeFixture *s,
                                       S1BootAPU *boot, Object *owner,
                                       MemoryRegion *sysmem)
{
    s->boot = boot;
    s->enabled = true;
    s->output_present = getenv("S1_APU_OUTPUT_PRESENT_FIXTURE") &&
        strcmp(getenv("S1_APU_OUTPUT_PRESENT_FIXTURE"), "1") == 0;
    s->timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, s1_apu_runtime_respond, s);
    boot->reset_observer = s1_apu_runtime_reset;
    boot->reset_opaque = s;
    memory_region_init_io(&s->request_region, owner,
        &s1_apu_runtime_request_ops, s, "s1-apu.explicit-runtime-request", 2);
    memory_region_add_subregion_overlap(sysmem, 0x7b0131ee,
                                        &s->request_region, 10);
}
#endif
