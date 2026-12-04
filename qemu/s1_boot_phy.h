/* Boot-only, write-driven PHY hypothesis for the real S1 loader2.
 * Register backing is independent per bank. Default completion is generated
 * only for commands seen in a dynamic guest trace; reset never seeds ready.
 * S1_BOOT_PHY_CAL_FIXTURE=1 separately opts into synthetic calibration data;
 * its period, pass window and request gating are not physical measurements. */
#ifndef S1_BOOT_PHY_H
#define S1_BOOT_PHY_H
#include "exec/memory.h"

#define S1_BOOT_PHY_BANKS 4
#define S1_BOOT_PHY_D_SCAN309_LAST 21u
#define S1_BOOT_PHY_SIZE 0x10000
#define S1_BOOT_PHY_CAL_PERIOD_MASK 0xff000000u
#define S1_BOOT_PHY_CAL_SAMPLE_MASK 0x03f00000u

typedef struct S1BootPHYBank {
    MemoryRegion region;
    uint32_t regs[S1_BOOT_PHY_SIZE / 4];
    uint32_t bank;
    unsigned trace_count;
    bool cal_fixture_enabled;
    bool cal_fixture_armed;
    bool cal_restart_armed;
    bool cal_next_eligible;
    bool cal_next_armed;
    bool cal_mode0_done;
    unsigned cal_d500_mode0_step;
    unsigned cal_d110_step;
    unsigned cal_d308_step;
    bool cal_d308_done;
    unsigned cal_dlate110_step;
    bool cal_dlate110_done;
    unsigned cal_dfpost340_step;
    unsigned cal_tail6203_step;
    unsigned cal_tail6203_second_step;
    unsigned cal_tail_loop_index;
    unsigned cal_tail_loop_writes;
    bool cal_tail_mode_armed;
    bool cal_tail_owned;
    unsigned cal_dround9_step;
    unsigned cal_dround10_step;
    unsigned cal_dround11_step;
    unsigned cal_dround12_step;
    unsigned cal_dround13_step;
    unsigned cal_dround14_step;
    unsigned cal_dround15_step;
    unsigned cal_dround16_step;
    unsigned cal_dround17_step;
    unsigned cal_dround18_step;
    unsigned cal_dround19_step;
    unsigned cal_dround20_step;
    unsigned cal_dround21_step;
    unsigned cal_dround22_step;
    unsigned cal_dround23_step;
    unsigned cal_dround24_step;
    unsigned cal_dround25_step;
    unsigned cal_post500_step;
    unsigned cal_post110_step;
    bool cal_post308_done;
    unsigned cal_post309_step;
    bool cal_late110_done;
    unsigned cal_post340_step;
    unsigned cal_round_index;
    unsigned cal_round_step;
    unsigned cal_scan_terminal_step;
    unsigned cal_scan309_index;
    unsigned cal_scan309_step;
    unsigned cal_scan_exit_step;
    bool cal_outer308_done;
    unsigned cal_outer309_step;
    unsigned cal_outer110_step;
    bool cal_outer110_second_done;
} S1BootPHYBank;

typedef struct S1BootPHY {
    S1BootPHYBank banks[S1_BOOT_PHY_BANKS];
} S1BootPHY;

static uint32_t s1_boot_phy_cal_selector(S1BootPHYBank *s)
{
    /* Natural mode0 traces: banks3D/3F wrote51; banks3C/3E wrote54. */
    return (s->bank == 0x7c3d || s->bank == 0x7c3f) ? 0x51 : 0x54;
}

static bool s1_boot_phy_cal_configured(S1BootPHYBank *s)
{
    /* Synthetic gating, not a measured hardware prerequisite list. */
    return s->regs[0x8080 / 4] == 0x01000000 &&
        s->regs[0x8084 / 4] == 0x02020202 &&
        s->regs[0x100 / 4] == 0x10010000 &&
        (s->regs[0xcc / 4] & 0x10000000u) &&
        s->regs[0x104 / 4] == s1_boot_phy_cal_selector(s) &&
        s->regs[0xa4 / 4] == 0 && s->regs[0x8c14 / 4] == 0;
}

static bool s1_boot_phy_cal_center(S1BootPHYBank *s, bool period)
{
    return s->regs[0x128 / 4] == (period ? 0x40000010u : 0x10u) &&
        s->regs[0x124 / 4] == 0xa400f010 &&
        !(s->regs[0x148 / 4] & S1_BOOT_PHY_CAL_SAMPLE_MASK);
}

static bool s1_boot_phy_cal_tuple(S1BootPHYBank *s)
{
    /* Exact synthetic tuple dynamically captured at4258/42A0. */
    return s->cal_fixture_enabled && s->cal_fixture_armed &&
        s->regs[0x104 / 4] == s1_boot_phy_cal_selector(s) &&
        s->regs[0xcc / 4] == 0x10000004 &&
        s1_boot_phy_cal_center(s, true);
}

static bool s1_boot_phy_cal_next_tuple(S1BootPHYBank *s)
{
    /* Separately captured at4454, before the next100 request executes. */
    return s->cal_fixture_enabled && s->cal_fixture_armed &&
        s->regs[0x104 / 4] == s1_boot_phy_cal_selector(s) &&
        s->regs[0xcc / 4] == 0x10000001 &&
        s1_boot_phy_cal_center(s, true);
}

static void s1_boot_phy_cal_invalidate(S1BootPHYBank *s)
{
    s->cal_fixture_armed = false;
    s->cal_restart_armed = false;
    s->cal_next_eligible = false;
    s->cal_next_armed = false;
    s->cal_mode0_done = false;
    s->cal_d500_mode0_step = 0;
    s->cal_d110_step = 0;
    s->cal_d308_step = 0;
    s->cal_d308_done = false;
    s->cal_dlate110_step = 0;
    s->cal_dlate110_done = false;
    s->cal_dfpost340_step = 0;
    s->cal_tail6203_step = 0;
    s->cal_tail6203_second_step = 0;
    s->cal_tail_loop_index = 0;
    s->cal_tail_loop_writes = 0;
    s->cal_tail_mode_armed = false;
    s->cal_tail_owned = false;
    s->cal_dround9_step = 0;
    s->cal_dround10_step = 0;
    s->cal_dround11_step = 0;
    s->cal_dround12_step = 0;
    s->cal_dround13_step = 0;
    s->cal_dround14_step = 0;
    s->cal_dround15_step = 0;
    s->cal_dround16_step = 0;
    s->cal_dround17_step = 0;
    s->cal_dround18_step = 0;
    s->cal_dround19_step = 0;
    s->cal_dround20_step = 0;
    s->cal_dround21_step = 0;
    s->cal_dround22_step = 0;
    s->cal_dround23_step = 0;
    s->cal_dround24_step = 0;
    s->cal_dround25_step = 0;
    s->cal_post500_step = 0;
    s->cal_post110_step = 0;
    s->cal_post308_done = false;
    s->cal_post309_step = 0;
    s->cal_late110_done = false;
    s->cal_post340_step = 0;
    s->cal_round_index = 0;
    s->cal_round_step = 0;
    s->cal_scan_terminal_step = 0;
    s->cal_scan309_index = 0;
    s->cal_scan309_step = 0;
    s->cal_scan_exit_step = 0;
    s->cal_outer308_done = false;
    s->cal_outer309_step = 0;
    s->cal_outer110_step = 0;
    s->cal_outer110_second_done = false;
    s->regs[0x128 / 4] &= ~S1_BOOT_PHY_CAL_PERIOD_MASK;
    s->regs[0x148 / 4] &= ~(S1_BOOT_PHY_CAL_SAMPLE_MASK | 3u);
}

static void s1_boot_phy_cal_write(S1BootPHYBank *s, hwaddr offset,
                                  uint32_t value)
{
    uint32_t phase, sample = 0;
    int magnitude, index;

    if (!s->cal_fixture_enabled) {
        return;
    }
    if (offset == 0x100) {
        /* Every new training start invalidates the old synthetic result. */
        s1_boot_phy_cal_invalidate(s);
    } else if (offset == 0x148) {
        bool next_armed = s->cal_next_armed;

        s1_boot_phy_cal_invalidate(s);
        if (value == 0x00100000 && s1_boot_phy_cal_configured(s)) {
            /* Explicit software fixture: P=64 and a [48,80] pass window.
             * The 3DCC/3BA8 arithmetic consumes +128[31:24], but neither
             * this period nor its generation/ownership is physically proven.
             * Arming alone generates no successful +148 sample. */
            s->cal_fixture_armed = true;
            s->regs[0x128 / 4] |= 0x40000000u;
            s->cal_next_armed = next_armed &&
                s1_boot_phy_cal_center(s, true);
        }
    } else if (offset == 0xcc) {
        if (!s->cal_fixture_armed || !s1_boot_phy_cal_configured(s) ||
            (value != 1 && value != 0x111 && value != 0x221 && value != 4)) {
            s1_boot_phy_cal_invalidate(s);
            return;
        }
        s->cal_next_armed = s->cal_next_armed && value == 1 &&
            s1_boot_phy_cal_next_tuple(s);
        /* +CC=1 is the observed setup write after +148. Only explicit
         * sample requests generate data; configuration writes do not.
         * Recheck this bank's configuration on every such request. */
        if (value == 0x111 || value == 0x221 || value == 4) {
            phase = s->regs[(value == 4 ? 0x124 : 0x128) / 4];
            magnitude = phase & 0xff;
            index = (phase & (value == 4 ? 0x08000000u : 0x200u)) ?
                64 + magnitude : 64 - magnitude;
            if (index >= 48 && index <= 80) {
                if (value == 4) {
                    sample = 7;
                } else if (value == 0x221) {
                    sample = 0x22;
                } else {
                    sample = (s->bank == 0x7c3d || s->bank == 0x7c3f) ?
                        0x14 : 0x11;
                }
            }
        }
        s->regs[0x148 / 4] =
            (s->regs[0x148 / 4] & ~S1_BOOT_PHY_CAL_SAMPLE_MASK) |
            (sample << 20);
    }
}

/* BankD4454 completion to D2A38, exactly ten writes captured from reset.
 * A new independent bank-local fixture source; C tokens and backed values
 * cannot create it. No D110 or F/E request is authorized by this table. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_d500_mode0_setup[] = {
    { 0x11c, 0x41000603 }, { 0xd0, 0x07a0dc81 }, { 0xd0, 0 },
    { 0xd0, 0x03e0dc01 }, { 0xd0, 0 }, { 0x11c, 0x41000601 },
    { 0x8084, 0x00020202 }, { 0x11c, 0x41000601 },
    { 0x14c, 3 }, { 0x134, 0x10000 },
};

/* Exact16 writes observed between successful2A38 and first46B0 request.
 * This is fixture provenance, not a measured physical command protocol. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_post500_setup[] = {
    { 0x124, 0xa0000110 }, { 0x124, 0xa400f010 },
    { 0xd0, 0x00b20aa1 }, { 0xd0, 0 },
    { 0xd0, 0x00b28aa1 }, { 0xd0, 0 },
    { 0xd0, 0x00b0f001 }, { 0xd0, 0 },
    { 0xd0, 0x00b14001 }, { 0xd0, 0 },
    { 0x1b8, 0 }, { 0x188, 0x03e0ffff },
    { 0x104, 0 }, { 0x108, 0 }, { 0xd8, 0 }, { 0xdc, 0 },
};

/* Actual46E0..4750 setup after first110 completion, including456C writes. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_post110_setup[] = {
    { 0x104, 0x789a3ce0 }, { 0x108, 0x710e4a56 },
    { 0xd8, 0x0e71b1a9 }, { 0xdc, 0x8764c232 },
    { 0x188, 0x03e0ffff }, { 0x12c, 0 },
    { 0xe4, 0x28 }, { 0xe0, 0x28 }, { 0x12c, 1 },
    { 0xe4, 0x28 }, { 0xe0, 0x28 },
};

/* C bank writes from the successful outer 340 through the first
 * final calibration command. The fixture only models its completion. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_tail6203_setup[] = {
    { 0x12c, 0x0 }, { 0x1b8, 0x3 },
    { 0x1c0, 0x10483e0 }, { 0x1ac, 0x3270 },
    { 0x19c, 0x1000927 }, { 0x8c34, 0x0 },
    { 0x80c0, 0x1 }, { 0x8508, 0x103 },
    { 0x80e0, 0x1 }, { 0x8084, 0x20202 },
    { 0x8250, 0x1 }, { 0x12c, 0x0 },
    { 0x12c, 0x0 }, { 0x12c, 0x8 },
    { 0x12c, 0x1 }, { 0x12c, 0x0 },
    { 0x12c, 0x100 }, { 0x12c, 0x200 },
    { 0x12c, 0x300 }, { 0x12c, 0x400 },
    { 0x12c, 0x500 }, { 0x12c, 0x600 },
    { 0x12c, 0x700 }, { 0x12c, 0x800 },
    { 0x12c, 0x7 }, { 0x12c, 0x107 },
    { 0x12c, 0x207 }, { 0x12c, 0x307 },
    { 0x12c, 0x407 }, { 0x12c, 0x507 },
    { 0x12c, 0x607 }, { 0x12c, 0x707 },
    { 0x12c, 0x807 }, { 0x19c, 0x927 },
};

/* The second tail request starts with the first ready acknowledgment,
 * then four sweeps of nine selector/result pairs before the mode write. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_tail6203_second_prefix[] = {
    { 0x8364, 1 }, { 0x8600, 0x121c }, { 0x8608, 0x121c },
    { 0x8624, 0x100 }, { 0x8628, 0x100 }, { 0x8718, 0x88001212 },
    { 0x118, 0x010000e1 }, { 0x19c, 0x01000927 },
};

enum {
    S1_TAIL6203_SWEEP_WRITES = 2 * 9,
    S1_TAIL6203_SECOND_SETUP_WRITES =
        ARRAY_SIZE(s1_boot_phy_tail6203_second_prefix) +
        4 * S1_TAIL6203_SWEEP_WRITES + 1,
};

static bool s1_boot_phy_match_second_tail6203(unsigned index, hwaddr offset,
                                             uint32_t value)
{
    unsigned sweep, position;

    if (index < ARRAY_SIZE(s1_boot_phy_tail6203_second_prefix)) {
        return offset == s1_boot_phy_tail6203_second_prefix[index].offset &&
               value == s1_boot_phy_tail6203_second_prefix[index].value;
    }
    if (index >= S1_TAIL6203_SECOND_SETUP_WRITES) {
        return false;
    }
    if (index == S1_TAIL6203_SECOND_SETUP_WRITES - 1) {
        return offset == 0x19c && value == 0x927;
    }

    index -= ARRAY_SIZE(s1_boot_phy_tail6203_second_prefix);
    sweep = index / S1_TAIL6203_SWEEP_WRITES;
    position = index % S1_TAIL6203_SWEEP_WRITES;
    if (position % 2) {
        return offset == 0x1a0 && value == (sweep < 2 ? 0x180 : 0x18f);
    }
    return offset == 0x12c && value == (((position / 2) << 8) |
                                      (sweep % 2 ? 7 : 0));
}

/* The final calibration runs three 31-point sweeps with two
 * configurations at each point and one closing command per sweep.
 * These fixture transitions follow the common observed C/D/F/E path. */
enum {
    S1_TAIL_COMMANDS_PER_SWEEP = 2 * 31 + 1,
    S1_TAIL_COMMAND_COUNT = 3 * S1_TAIL_COMMANDS_PER_SWEEP,
};

static uint32_t s1_boot_phy_tail_loop_command(unsigned index)
{
    unsigned sweep = index / S1_TAIL_COMMANDS_PER_SWEEP;
    unsigned position = index % S1_TAIL_COMMANDS_PER_SWEEP;

    return position == S1_TAIL_COMMANDS_PER_SWEEP - 1 ||
           (sweep == 2 && position % 2 == 0) ? 0xff00e203 : 0xff006203;
}

static unsigned s1_boot_phy_tail_loop_setup_writes(unsigned index)
{
    static const unsigned setup_counts[][2] = {
        { 153, 81 }, { 145, 77 }, { 89, 49 },
    };
    unsigned sweep = index / S1_TAIL_COMMANDS_PER_SWEEP;
    unsigned position = index % S1_TAIL_COMMANDS_PER_SWEEP;

    return position == 0 ? 45 : setup_counts[sweep][position % 2];
}

/* Actual post340 sample selectors, helper setup and first round308 setup.
 * This separate fixture chain cannot borrow the first4750 request token. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_post340_setup[] = {
    { 0x12c, 0x00000000 },
    { 0x12c, 0x00000100 },
    { 0x12c, 0x00000200 },
    { 0x12c, 0x00000300 },
    { 0x12c, 0x00000400 },
    { 0x12c, 0x00000500 },
    { 0x12c, 0x00000600 },
    { 0x12c, 0x00000700 },
    { 0x12c, 0x00000800 },
    { 0x12c, 0x00000007 },
    { 0x12c, 0x00000107 },
    { 0x12c, 0x00000207 },
    { 0x12c, 0x00000307 },
    { 0x12c, 0x00000407 },
    { 0x12c, 0x00000507 },
    { 0x12c, 0x00000607 },
    { 0x12c, 0x00000707 },
    { 0x12c, 0x00000807 },
    { 0x12c, 0x00000000 },
    { 0xe4, 0x00000028 },
    { 0xe0, 0x00000028 },
    { 0x12c, 0x00000001 },
    { 0xe4, 0x00000028 },
    { 0xe0, 0x00000028 },
    { 0x1b8, 0x00000000 },
    { 0x12c, 0x00000000 },
    { 0x1c8, 0x00000085 },
    { 0x12c, 0x00000007 },
    { 0x1c8, 0x00000085 },
};

/* Only observed next D round point9 writes after successful point8.
 * Its success seeds only the separately captured point10 chain. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround9_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0x95 }, { 0x12c, 7 }, { 0x1c8, 0x95 },
};

/* Only observed next D round point10 writes after successful point9. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround10_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0xa5 }, { 0x12c, 7 }, { 0x1c8, 0xa5 },
};

/* Only captured D point11 writes after successful point10. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround11_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0xb5 }, { 0x12c, 7 }, { 0x1c8, 0xb5 },
};

/* Only captured D point12 writes after successful point11. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround12_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0xc5 }, { 0x12c, 7 }, { 0x1c8, 0xc5 },
};

/* Only captured D point13 writes after successful point12. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround13_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0xd5 }, { 0x12c, 7 }, { 0x1c8, 0xd5 },
};

/* Only captured D point14 writes after successful point13. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround14_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0xe5 }, { 0x12c, 7 }, { 0x1c8, 0xe5 },
};

/* Only captured D point15 writes after successful point14. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround15_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0xf5 }, { 0x12c, 7 }, { 0x1c8, 0xf5 },
};

/* Only captured D point16 writes after successful point15. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround16_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0x105 }, { 0x12c, 7 }, { 0x1c8, 0x105 },
};

/* Only captured D point17 writes after successful point16. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround17_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0x115 }, { 0x12c, 7 }, { 0x1c8, 0x115 },
};

/* Only captured D point18 writes after successful point17. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround18_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0x125 }, { 0x12c, 7 }, { 0x1c8, 0x125 },
};

/* Only captured D point19 writes after successful point18. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround19_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0x135 }, { 0x12c, 7 }, { 0x1c8, 0x135 },
};

/* Only captured D point20 writes after successful point19. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround20_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0x145 }, { 0x12c, 7 }, { 0x1c8, 0x145 },
};

/* Only captured D point21 writes after successful point20. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround21_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0x155 }, { 0x12c, 7 }, { 0x1c8, 0x155 },
};

/* Only captured D point22 writes after successful point21. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround22_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0x165 }, { 0x12c, 7 }, { 0x1c8, 0x165 },
};

/* Only captured D point23 writes after successful point22. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround23_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0x175 }, { 0x12c, 7 }, { 0x1c8, 0x175 },
};

/* Only captured D point24 writes after successful point23. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround24_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0x185 }, { 0x12c, 7 }, { 0x1c8, 0x185 },
};

/* Only captured D point25 writes after successful point24. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_dround25_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 }, { 0x12c, 0 },
    { 0x1c8, 0x195 }, { 0x12c, 7 }, { 0x1c8, 0x195 },
};

/* Actual point25 result selectors/final writeback, then first4BE0 setup.
 * Separate terminal provenance; matching idle register values is insufficient. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_scan_terminal_setup[] = {
    { 0x12c, 0 }, { 0x12c, 6 },
    { 0x12c, 0 }, { 0x1c8, 0x115 },
    { 0x12c, 7 }, { 0x1c8, 0x115 },
    { 0x12c, 0 }, { 0x1c8, 0x115 },
    { 0xd0, 0x0960dc81 }, { 0xd0, 0 },
    { 0xd0, 0x0960e001 }, { 0xd0, 0 },
};

/* Actual4E6C command acknowledgement, lane cleanup, exitD0, outer188. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_scan_exit_setup[] = {
    { 0x8364, 1 }, { 0x12c, 0 }, { 0x1c8, 0x114 },
    { 0x12c, 7 }, { 0x1c8, 0x114 }, { 0x12c, 0 },
    { 0xd0, 0x03c0dc01 }, { 0xd0, 0 }, { 0x188, 0x03e0ffff },
};

/* Actual2BBC..2C30 writes following the independent outer2B74 response. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_outer110_setup[] = {
    { 0x1b8, 1 }, { 0x140, 0x10 },
    { 0x104, 0xaa00aa00 }, { 0x108, 0xaa00aa00 },
    { 0xd8, 0xaa00aa00 }, { 0xdc, 0xaa00aa00 },
    { 0x188, 0x03f0ffff },
};

/* Actual2C80..2CC0 after successful first2C40, not the old47F8 context. */
static const struct {
    hwaddr offset;
    uint32_t value;
} s1_boot_phy_outer110_second_setup[] = {
    { 0x188, 0x03e0ffff }, { 0x104, 0x789a3ce0 },
    { 0x108, 0x710e4a56 }, { 0xd8, 0x0e71b1a9 }, { 0xdc, 0x8764c232 },
};

static uint64_t s1_boot_phy_read(void *opaque, hwaddr offset, unsigned size)
{
    S1BootPHYBank *s = opaque;
    return s->regs[offset / 4];
}

static void s1_boot_phy_write(void *opaque, hwaddr offset,
                              uint64_t value, unsigned size)
{
    S1BootPHYBank *s = opaque;
    uint32_t stored = value;
    uint32_t previous = s->regs[offset / 4];
    bool cal_restart = offset == 0x100 && value == 0x10010000 &&
        s->cal_restart_armed && s1_boot_phy_cal_configured(s) &&
        s1_boot_phy_cal_tuple(s);
    bool next_restart = offset == 0x100 && value == 0x10010000 &&
        s->cal_next_armed && s1_boot_phy_cal_configured(s) &&
        s1_boot_phy_cal_next_tuple(s);
    bool next_initial = offset == 0x100 && value == 0x10010000 &&
        s->cal_next_eligible && s->cal_fixture_enabled &&
        s->regs[0x100 / 4] == 0x00010000 &&
        s->regs[0x104 / 4] == 0 && s->regs[0xcc / 4] == 4 &&
        s->regs[0xa4 / 4] == 0 && s->regs[0x8c14 / 4] == 0 &&
        s->regs[0x8080 / 4] == 0x01000000 &&
        s->regs[0x8084 / 4] == 0x02020202 &&
        s1_boot_phy_cal_center(s, false);

    bool ce_bank = s->bank == 0x7c3c || s->bank == 0x7c3e;

    /* C/E independently reach this separate 2A38 request.
     * Require the real final4454 chain, its captured final configuration,
     * and the newly written11C/14C/134 tuple. This fixture alone now also
     * produces148.low2=3, required by the actual next2A64/2A6C check. */
    bool post_mode0 = offset == 0x100 && value == 0x50000000 &&
        ce_bank && s->cal_fixture_enabled && s->cal_mode0_done &&
        previous == 0x00010000 && s->regs[0xcc / 4] == 1 &&
        s->regs[0x104 / 4] == s1_boot_phy_cal_selector(s) &&
        s1_boot_phy_cal_center(s, false) && s->regs[0x148 / 4] == 0 &&
        s->regs[0x11c / 4] == 0x41000601 &&
        s->regs[0x14c / 4] == 3 && s->regs[0x134 / 4] == 0x10000 &&
        s->regs[0x8080 / 4] == 0x01000000 &&
        s->regs[0x8084 / 4] == 0x00020202 &&
        s->regs[0xa4 / 4] == 0 && s->regs[0x8c14 / 4] == 0;

    /* Separately observed D2A38. Its own successful4454 and all ten
     * subsequent D writes are required, even though C has a similar tuple. */
    bool d500 = offset == 0x100 && value == 0x50000000 &&
        s->bank == 0x7c3d && s->cal_fixture_enabled && s->cal_mode0_done &&
        s->cal_d500_mode0_step == ARRAY_SIZE(s1_boot_phy_d500_mode0_setup) + 1 &&
        previous == 0x00010000 && s->regs[0xcc / 4] == 1 &&
        s->regs[0x104 / 4] == 0x51 && s1_boot_phy_cal_center(s, false) &&
        s->regs[0x148 / 4] == 0 && s->regs[0x11c / 4] == 0x41000601 &&
        s->regs[0x14c / 4] == 3 && s->regs[0x134 / 4] == 0x10000 &&
        s->regs[0x8080 / 4] == 0x01000000 &&
        s->regs[0x8084 / 4] == 0x00020202 &&
        s->regs[0xa4 / 4] == 0 && s->regs[0x8c14 / 4] == 0;

    /* F has an independently observed, bank-local mode0 and ten-write chain. */
    bool f500 = offset == 0x100 && value == 0x50000000 &&
        s->bank == 0x7c3f && s->cal_fixture_enabled && s->cal_mode0_done &&
        s->cal_d500_mode0_step == ARRAY_SIZE(s1_boot_phy_d500_mode0_setup) + 1 &&
        previous == 0x00010000 && s->regs[0xcc / 4] == 1 &&
        s->regs[0x104 / 4] == 0x51 && s1_boot_phy_cal_center(s, false) &&
        s->regs[0x148 / 4] == 0 && s->regs[0x11c / 4] == 0x41000601 &&
        s->regs[0x14c / 4] == 3 && s->regs[0x134 / 4] == 0x10000 &&
        s->regs[0x8080 / 4] == 0x01000000 &&
        s->regs[0x8084 / 4] == 0x00020202 &&
        s->regs[0xa4 / 4] == 0 && s->regs[0x8c14 / 4] == 0;

    /* First110 only: generated500 result plus its whole observed setup.
     * The old4454 authorization was consumed by500 and cannot be reused. */
    bool post110 = offset == 0x100 && value == 0x11000000 &&
        ce_bank && s->cal_fixture_enabled &&
        s->cal_post500_step == ARRAY_SIZE(s1_boot_phy_post500_setup) + 1 &&
        previous == 0x40000000 && s->regs[0x148 / 4] == 3 &&
        s->regs[0xcc / 4] == 1 && s->regs[0xa4 / 4] == 0 &&
        s->regs[0x104 / 4] == 0 && s->regs[0x108 / 4] == 0 &&
        s->regs[0xd0 / 4] == 0 && s->regs[0xd8 / 4] == 0 &&
        s->regs[0xdc / 4] == 0 && s->regs[0x11c / 4] == 0x41000601 &&
        s1_boot_phy_cal_center(s, false) &&
        s->regs[0x134 / 4] == 0x10000 && s->regs[0x14c / 4] == 3 &&
        s->regs[0x188 / 4] == 0x03e0ffff && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x8080 / 4] == 0x01000000 &&
        s->regs[0x8084 / 4] == 0x00020202 &&
        s->regs[0x8c14 / 4] == 0 && s->regs[0x8c30 / 4] == 0x80000002;

    /* Independently captured D46B0, sourced only by successful D500.
     * Shared sixteen-write data does not share a C bank authorization. */
    bool d110 = offset == 0x100 && value == 0x11000000 &&
        s->bank == 0x7c3d && s->cal_fixture_enabled &&
        s->cal_d110_step == ARRAY_SIZE(s1_boot_phy_post500_setup) + 1 &&
        previous == 0x40000000 && s->regs[0x148 / 4] == 3 &&
        s->regs[0xcc / 4] == 1 && s->regs[0xa4 / 4] == 0 &&
        s->regs[0x104 / 4] == 0 && s->regs[0x108 / 4] == 0 &&
        s->regs[0xd0 / 4] == 0 && s->regs[0xd8 / 4] == 0 &&
        s->regs[0xdc / 4] == 0 && s->regs[0x11c / 4] == 0x41000601 &&
        s1_boot_phy_cal_center(s, false) &&
        s->regs[0x134 / 4] == 0x10000 && s->regs[0x14c / 4] == 3 &&
        s->regs[0x188 / 4] == 0x03e0ffff && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x8080 / 4] == 0x01000000 &&
        s->regs[0x8084 / 4] == 0x00020202 &&
        s->regs[0x8c14 / 4] == 0 && s->regs[0x8c30 / 4] == 0x80000002;

    /* F46B0 is sourced only by F500 and the captured bank-local writes. */
    bool f110 = offset == 0x100 && value == 0x11000000 &&
        s->bank == 0x7c3f && s->cal_fixture_enabled &&
        s->cal_d110_step == ARRAY_SIZE(s1_boot_phy_post500_setup) + 1 &&
        previous == 0x40000000 && s->regs[0x148 / 4] == 3 &&
        s->regs[0xcc / 4] == 1 && s->regs[0xa4 / 4] == 0 &&
        s->regs[0x104 / 4] == 0 && s->regs[0x108 / 4] == 0 &&
        s->regs[0xd0 / 4] == 0 && s->regs[0xd8 / 4] == 0 &&
        s->regs[0xdc / 4] == 0 && s->regs[0x11c / 4] == 0x41000601 &&
        s1_boot_phy_cal_center(s, false) &&
        s->regs[0x134 / 4] == 0x10000 && s->regs[0x14c / 4] == 3 &&
        s->regs[0x188 / 4] == 0x03e0ffff && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x8080 / 4] == 0x01000000 &&
        s->regs[0x8084 / 4] == 0x00020202 &&
        s->regs[0x8c14 / 4] == 0 && s->regs[0x8c30 / 4] == 0x80000002;

    /* Only the actual firstC308 request; no later309/status hypothesis. */
    bool post308 = offset == 0x100 && value == 0x30800000 &&
        ce_bank && s->cal_fixture_enabled &&
        s->cal_post110_step == ARRAY_SIZE(s1_boot_phy_post110_setup) + 1 &&
        previous == 0x01000000 && s->regs[0x148 / 4] == 0 &&
        s->regs[0xcc / 4] == 1 && s->regs[0xa4 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0xd8 / 4] == 0x0e71b1a9 &&
        s->regs[0xdc / 4] == 0x8764c232 && s->regs[0xd0 / 4] == 0 &&
        s->regs[0x11c / 4] == 0x41000601 &&
        s1_boot_phy_cal_center(s, false) &&
        s->regs[0x134 / 4] == 0x10000 && s->regs[0x14c / 4] == 3 &&
        s->regs[0x188 / 4] == 0x03e0ffff && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x12c / 4] == 1 &&
        s->regs[0xe0 / 4] == 0x28 && s->regs[0xe4 / 4] == 0x28 &&
        s->regs[0x8080 / 4] == 0x01000000 &&
        s->regs[0x8084 / 4] == 0x00020202 &&
        s->regs[0x8c14 / 4] == 0 && s->regs[0x8c30 / 4] == 0x80000002;

    /* D4750 independently captured; C46B0 completion is not a source. */
    bool d308 = offset == 0x100 && value == 0x30800000 &&
        s->bank == 0x7c3d && s->cal_fixture_enabled &&
        s->cal_d308_step == ARRAY_SIZE(s1_boot_phy_post110_setup) + 1 &&
        previous == 0x01000000 && s->regs[0x148 / 4] == 0 &&
        s->regs[0xcc / 4] == 1 && s->regs[0xa4 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0xd8 / 4] == 0x0e71b1a9 &&
        s->regs[0xdc / 4] == 0x8764c232 && s->regs[0xd0 / 4] == 0 &&
        s->regs[0x11c / 4] == 0x41000601 &&
        s1_boot_phy_cal_center(s, false) &&
        s->regs[0x134 / 4] == 0x10000 && s->regs[0x14c / 4] == 3 &&
        s->regs[0x188 / 4] == 0x03e0ffff && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x12c / 4] == 1 &&
        s->regs[0xe0 / 4] == 0x28 && s->regs[0xe4 / 4] == 0x28 &&
        s->regs[0x8080 / 4] == 0x01000000 &&
        s->regs[0x8084 / 4] == 0x00020202 &&
        s->regs[0x8c14 / 4] == 0 && s->regs[0x8c30 / 4] == 0x80000002;

    /* F 308 requires its own captured predecessor and setup. */
    bool f308 = offset == 0x100 && value == 0x30800000 &&
        s->bank == 0x7c3f && s->cal_fixture_enabled &&
        s->cal_d308_step == ARRAY_SIZE(s1_boot_phy_post110_setup) + 1 &&
        previous == 0x01000000 && s->regs[0x148 / 4] == 0 &&
        s->regs[0xcc / 4] == 1 && s->regs[0xa4 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0xd8 / 4] == 0x0e71b1a9 &&
        s->regs[0xdc / 4] == 0x8764c232 && s->regs[0xd0 / 4] == 0 &&
        s->regs[0x11c / 4] == 0x41000601 &&
        s1_boot_phy_cal_center(s, false) &&
        s->regs[0x134 / 4] == 0x10000 && s->regs[0x14c / 4] == 3 &&
        s->regs[0x188 / 4] == 0x03e0ffff && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x12c / 4] == 1 &&
        s->regs[0xe0 / 4] == 0x28 && s->regs[0xe4 / 4] == 0x28 &&
        s->regs[0x8080 / 4] == 0x01000000 &&
        s->regs[0x8084 / 4] == 0x00020202 &&
        s->regs[0x8c14 / 4] == 0 && s->regs[0x8c30 / 4] == 0x80000002;

    /* Actual4780 follows successful308 with no intervening PHY write.
     * The private token therefore carries the already checked full tuple;
     * any write, including an identical configuration rewrite, consumes it. */
    bool post309 = offset == 0x100 && value == 0x30900000 &&
        s->cal_fixture_enabled && ce_bank &&
        s->cal_post308_done && previous == 0x20800000 &&
        s->regs[0x148 / 4] == 0;

    /* New D4780 follows D4750 with no intervening same-bank write. */
    bool d309 = offset == 0x100 && value == 0x30900000 &&
        s->cal_fixture_enabled && s->bank == 0x7c3d &&
        s->cal_d308_done && previous == 0x20800000 &&
        s->regs[0x148 / 4] == 0;

    /* F 309 requires its own captured predecessor and setup. */
    bool f309 = offset == 0x100 && value == 0x30900000 &&
        s->cal_fixture_enabled && s->bank == 0x7c3f &&
        s->cal_d308_done && previous == 0x20800000 &&
        s->regs[0x148 / 4] == 0;

    /* Independently captured47F8 request: successful309 then exactly
     *80A0=bit28/0/bit28. No first110 or old500 token may substitute. */
    bool late110 = offset == 0x100 && value == 0x11000000 &&
        s->cal_fixture_enabled && ce_bank &&
        s->cal_post309_step == 4 && previous == 0x20900000 &&
        s->regs[0x148 / 4] == 0 && s->regs[0x80a0 / 4] == 0x10000000;

    /* Independently recorded D47F8: own D309 plus three exact80A0 writes. */
    bool dlate110 = offset == 0x100 && value == 0x11000000 &&
        s->cal_fixture_enabled && s->bank == 0x7c3d &&
        s->cal_dlate110_step == 4 && previous == 0x20900000 &&
        s->regs[0x148 / 4] == 0 && s->regs[0x80a0 / 4] == 0x10000000;

    /* F late110 requires its own captured predecessor and setup. */
    bool flate110 = offset == 0x100 && value == 0x11000000 &&
        s->cal_fixture_enabled && s->bank == 0x7c3f &&
        s->cal_dlate110_step == 4 && previous == 0x20900000 &&
        s->regs[0x148 / 4] == 0 && s->regs[0x80a0 / 4] == 0x10000000;

    /* Actual4828 follows the successful late110 without a PHY write.
     * Its private token carries the validated tuple; any extra write,
     * including a same-value rewrite, permanently consumes it. */
    bool post340 = offset == 0x100 && value == 0x34000000 &&
        s->cal_fixture_enabled && ce_bank &&
        s->cal_late110_done && previous == 0x01000000 &&
        s->regs[0x148 / 4] == 0;

    /* New D4828 only: D47F8 completion, no intervening D write. */
    bool d340 = offset == 0x100 && value == 0x34000000 &&
        s->cal_fixture_enabled && s->bank == 0x7c3d &&
        s->cal_dlate110_done && previous == 0x01000000 &&
        s->regs[0x148 / 4] == 0;

    /* F 340 requires its own captured predecessor and setup. */
    bool f340 = offset == 0x100 && value == 0x34000000 &&
        s->cal_fixture_enabled && s->bank == 0x7c3f &&
        s->cal_dlate110_done && previous == 0x01000000 &&
        s->regs[0x148 / 4] == 0;

    bool df_bank = s->bank == 0x7c3d || s->bank == 0x7c3f;

    /* First 49CC request on D or F: own 340 completion and all 29
     * captured setup writes in that bank. */
    bool df_round308_first = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dfpost340_step == ARRAY_SIZE(s1_boot_phy_post340_setup) + 1 &&
        previous == 0x24000003 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0x85 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* D/F point9 request: success of point8 then
     * exactly six point9 selector/tap writes; only point10 can follow. */
    bool dround308next = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround9_step == ARRAY_SIZE(s1_boot_phy_dround9_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0x95 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point10: point9 success plus its exact six writes.
     * Its success seeds only the separately captured point11 chain. */
    bool dround308point10 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround10_step == ARRAY_SIZE(s1_boot_phy_dround10_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0xa5 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point11: point10 success plus its exact six writes.
     * Its success seeds only the separately captured point12 chain. */
    bool dround308point11 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround11_step == ARRAY_SIZE(s1_boot_phy_dround11_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0xb5 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point12: point11 success plus its exact six C5 writes.
     * Its success seeds only the separately captured point13 chain. */
    bool dround308point12 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround12_step == ARRAY_SIZE(s1_boot_phy_dround12_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0xc5 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point13: point12 success plus its exact six D5 writes. */
    bool dround308point13 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround13_step == ARRAY_SIZE(s1_boot_phy_dround13_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0xd5 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point14: point13 success plus its exact six E5 writes.
     * Its success seeds only the separately captured point15 chain. */
    bool dround308point14 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround14_step == ARRAY_SIZE(s1_boot_phy_dround14_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0xe5 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point15: point14 success plus its exact six F5 writes.
     * Its success seeds only the separately captured point16 chain. */
    bool dround308point15 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround15_step == ARRAY_SIZE(s1_boot_phy_dround15_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0xf5 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point16: point15 success plus its exact six 0x105 writes.
     * Its success seeds only the separately captured point17 chain. */
    bool dround308point16 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround16_step == ARRAY_SIZE(s1_boot_phy_dround16_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0x105 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point17: point16 success plus its exact six 0x115 writes.
     * Its success seeds only the separately captured point18 chain. */
    bool dround308point17 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround17_step == ARRAY_SIZE(s1_boot_phy_dround17_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0x115 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point18: point17 success plus its exact six 0x125 writes.
     * Its success seeds only the separately captured point19 chain. */
    bool dround308point18 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround18_step == ARRAY_SIZE(s1_boot_phy_dround18_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0x125 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point19: point18 success plus its exact six 0x135 writes.
     * Its success seeds only the separately captured point20 chain. */
    bool dround308point19 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround19_step == ARRAY_SIZE(s1_boot_phy_dround19_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0x135 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point20: point19 success plus its exact six 0x145 writes.
     * Its success seeds only the separately captured point21 chain. */
    bool dround308point20 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround20_step == ARRAY_SIZE(s1_boot_phy_dround20_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0x145 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point21: point20 success plus its exact six 0x155 writes.
     * Its success seeds only the separately captured point22 chain. */
    bool dround308point21 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround21_step == ARRAY_SIZE(s1_boot_phy_dround21_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0x155 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point22: point21 success plus its exact six 0x165 writes.
     * Its success seeds only the separately captured point23 chain. */
    bool dround308point22 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround22_step == ARRAY_SIZE(s1_boot_phy_dround22_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0x165 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point23: point22 success plus its exact six 0x175 writes.
     * Its success seeds only the separately captured point24 chain. */
    bool dround308point23 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround23_step == ARRAY_SIZE(s1_boot_phy_dround23_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0x175 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point24: point23 success plus its exact six 0x185 writes.
     * Its success seeds only the separately captured point25 chain. */
    bool dround308point24 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround24_step == ARRAY_SIZE(s1_boot_phy_dround24_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0x185 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured D/F point25: point24 success plus its exact six 0x195 writes.
     * No point26 source is enabled by this request. */
    bool dround308point25 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_dround25_step == ARRAY_SIZE(s1_boot_phy_dround25_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0x195 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* Captured49CC round308 has29 intervening same-bank writes after340.
     * Only the complete new chain authorizes bit28 clear; no later309,
     * low2 result, or1A0 sample is generated by this request. */
    bool round308 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && ce_bank &&
        s->cal_post340_step == ARRAY_SIZE(s1_boot_phy_post340_setup) + 1 &&
        previous == 0x24000003 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 0x85 && s->regs[0x1b8 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x104 / 4] == 0x789a3ce0 &&
        s->regs[0x108 / 4] == 0x710e4a56;

    /* Real492C scan visits8..25. After the separately proven first85
     * request, each following point requires the two result read selectors
     * (0/6) then fresh0/tap/7/tap setup. No308 completion outside that
     * finite sequence, and no synthetic1AC/1D4 result generation. */
    unsigned round_index = s->cal_round_index;
    bool round_next = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && ce_bank &&
        round_index >= 9 && round_index <= 25 && s->cal_round_step == 6 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 7 &&
        s->regs[0x1c8 / 4] == 5 + (round_index << 4) &&
        s->regs[0x148 / 4] == 0 && s->regs[0x1c0 / 4] == 0x000483e0;

    /* Only the captured zero-result path reaches this first4D14 request.
     * No later index, new samples, old4780 token or arbitrary309 ACK. */
    bool scan309 = offset == 0x100 && value == 0x30900000 &&
        s->cal_fixture_enabled && ce_bank &&
        s->cal_scan_terminal_step ==
            ARRAY_SIZE(s1_boot_phy_scan_terminal_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 0 &&
        s->regs[0x1c8 / 4] == 0x115 && s->regs[0xd0 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 &&
        s->regs[0x148 / 4] == 0 && s->regs[0x1a0 / 4] == 0 &&
        s->regs[0x1ac / 4] == 0 && s->regs[0x1d4 / 4] == 0;

    /* D/F first4D14 reuses the same twelve writes, seeded by D point25. */
    bool dscan309 = offset == 0x100 && value == 0x30900000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_scan_terminal_step ==
            ARRAY_SIZE(s1_boot_phy_scan_terminal_setup) + 1 &&
        previous == 0x20800000 && s->regs[0x12c / 4] == 0 &&
        s->regs[0x1c8 / 4] == 0x115 && s->regs[0xd0 / 4] == 0 &&
        s->regs[0x1c0 / 4] == 0x000483e0 &&
        s->regs[0x148 / 4] == 0 && s->regs[0x1a0 / 4] == 0 &&
        s->regs[0x1ac / 4] == 0 && s->regs[0x1d4 / 4] == 0;

    /* Captured4BE0 iteration1 follows pulse/selectors/newD0 after index0.
     * The same original finite loop admits only indices1..21. These remain
     * zero-result fixture responses, not measured physical calibration. */
    unsigned scan309_index = s->cal_scan309_index;
    bool scan309_next = offset == 0x100 && value == 0x30900000 &&
        s->cal_fixture_enabled && ce_bank &&
        scan309_index >= 1 && scan309_index <= 21 &&
        s->cal_scan309_step == 7 && previous == 0x20900000 &&
        s->regs[0x12c / 4] == 6 && s->regs[0x1c8 / 4] == 0x115 &&
        s->regs[0xd0 / 4] == 0 && s->regs[0x80a0 / 4] == 0x10000000 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* D/F indices follow the captured finite scan in each bank. */
    bool dscan309_next = offset == 0x100 && value == 0x30900000 &&
        s->cal_fixture_enabled && df_bank &&
        scan309_index >= 1 && scan309_index <= S1_BOOT_PHY_D_SCAN309_LAST &&
        s->cal_scan309_step == 7 && previous == 0x20900000 &&
        s->regs[0x12c / 4] == 6 && s->regs[0x1c8 / 4] == 0x115 &&
        s->regs[0xd0 / 4] == 0 && s->regs[0x80a0 / 4] == 0x10000000 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* New4E3C command captured only after all22 independent309 requests
     * and the final pulse/result selectors. Never generalize opcode0E. */
    bool scan0e = offset == 0x8360 && value == 0xff000b0e &&
        s->cal_fixture_enabled && ce_bank &&
        scan309_index == 22 && s->cal_scan309_step == 5 &&
        s->regs[0x100 / 4] == 0x20900000 &&
        s->regs[0x12c / 4] == 6 && s->regs[0x1c8 / 4] == 0x115 &&
        s->regs[0xd0 / 4] == 0 && s->regs[0x80a0 / 4] == 0x10000000 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0 && !(s->regs[0x8364 / 4] & 1);

    /* D/F command requires its own final 4BE0 result selectors. */
    bool dscan0e = offset == 0x8360 && value == 0xff000b0e &&
        s->cal_fixture_enabled && df_bank &&
        scan309_index == 22 && s->cal_scan309_step == 5 &&
        s->regs[0x100 / 4] == 0x20900000 &&
        s->regs[0x12c / 4] == 6 && s->regs[0x1c8 / 4] == 0x115 &&
        s->regs[0xd0 / 4] == 0 && s->regs[0x80a0 / 4] == 0x10000000 &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0 && !(s->regs[0x8364 / 4] & 1);

    /* Actual outer2B44 is a new request, not a replay of4750/49CC. */
    bool outer308 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && ce_bank &&
        s->cal_scan_exit_step == ARRAY_SIZE(s1_boot_phy_scan_exit_setup) + 1 &&
        previous == 0x20900000 && s->regs[0x12c / 4] == 0 &&
        s->regs[0x1c8 / 4] == 0x114 && s->regs[0xd0 / 4] == 0 &&
        s->regs[0x188 / 4] == 0x03e0ffff &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0 && !(s->regs[0x8364 / 4] & 1);

    /* D/F outer308, independently captured. */
    bool douter308 = offset == 0x100 && value == 0x30800000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_scan_exit_step == ARRAY_SIZE(s1_boot_phy_scan_exit_setup) + 1 &&
        previous == 0x20900000 && s->regs[0x12c / 4] == 0 &&
        s->regs[0x1c8 / 4] == 0x114 && s->regs[0xd0 / 4] == 0 &&
        s->regs[0x188 / 4] == 0x03e0ffff &&
        s->regs[0x1c0 / 4] == 0x000483e0 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0 && !(s->regs[0x8364 / 4] & 1);

    /* Actual2B74 follows successful2B44 with no intervening PHY write.
     * Its new one-shot source cannot borrow the old4750 or4D14 state. */
    bool outer309 = offset == 0x100 && value == 0x30900000 &&
        s->cal_fixture_enabled && ce_bank &&
        s->cal_outer308_done && previous == 0x20800000 &&
        s->regs[0x1c8 / 4] == 0x114 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* D/F outer309, independently captured. */
    bool douter309 = offset == 0x100 && value == 0x30900000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_outer308_done && previous == 0x20800000 &&
        s->regs[0x1c8 / 4] == 0x114 && s->regs[0x148 / 4] == 0 &&
        s->regs[0x1a0 / 4] == 0 && s->regs[0x1ac / 4] == 0 &&
        s->regs[0x1d4 / 4] == 0;

    /* First2C40 only; no old47F8 pulse or manual register tuple can arm it. */
    bool outer110 = offset == 0x100 && value == 0x11000000 &&
        s->cal_fixture_enabled && ce_bank &&
        s->cal_outer309_step == ARRAY_SIZE(s1_boot_phy_outer110_setup) + 1 &&
        previous == 0x20900000 && s->regs[0x1b8 / 4] == 1 &&
        s->regs[0x140 / 4] == 0x10 && s->regs[0x104 / 4] == 0xaa00aa00 &&
        s->regs[0x108 / 4] == 0xaa00aa00 && s->regs[0xd8 / 4] == 0xaa00aa00 &&
        s->regs[0xdc / 4] == 0xaa00aa00 && s->regs[0x188 / 4] == 0x03f0ffff &&
        s->regs[0x12c / 4] == 0 && s->regs[0x1c8 / 4] == 0x114 &&
        s->regs[0x148 / 4] == 0 && s->regs[0x1a0 / 4] == 0 &&
        s->regs[0x1ac / 4] == 0 && s->regs[0x1d4 / 4] == 0;

    /* D/F outer110, independently captured. */
    bool douter110 = offset == 0x100 && value == 0x11000000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_outer309_step == ARRAY_SIZE(s1_boot_phy_outer110_setup) + 1 &&
        previous == 0x20900000 && s->regs[0x1b8 / 4] == 1 &&
        s->regs[0x140 / 4] == 0x10 && s->regs[0x104 / 4] == 0xaa00aa00 &&
        s->regs[0x108 / 4] == 0xaa00aa00 && s->regs[0xd8 / 4] == 0xaa00aa00 &&
        s->regs[0xdc / 4] == 0xaa00aa00 && s->regs[0x188 / 4] == 0x03f0ffff &&
        s->regs[0x12c / 4] == 0 && s->regs[0x1c8 / 4] == 0x114 &&
        s->regs[0x148 / 4] == 0 && s->regs[0x1a0 / 4] == 0 &&
        s->regs[0x1ac / 4] == 0 && s->regs[0x1d4 / 4] == 0;

    bool outer110_second = offset == 0x100 && value == 0x11000000 &&
        s->cal_fixture_enabled && ce_bank &&
        s->cal_outer110_step == ARRAY_SIZE(s1_boot_phy_outer110_second_setup) + 1 &&
        previous == 0x01000000 && s->regs[0x1b8 / 4] == 1 &&
        s->regs[0x140 / 4] == 0x10 && s->regs[0x188 / 4] == 0x03e0ffff &&
        s->regs[0x104 / 4] == 0x789a3ce0 && s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0xd8 / 4] == 0x0e71b1a9 && s->regs[0xdc / 4] == 0x8764c232 &&
        s->regs[0x12c / 4] == 0 && s->regs[0x1c8 / 4] == 0x114 &&
        s->regs[0x148 / 4] == 0 && s->regs[0x1a0 / 4] == 0 &&
        s->regs[0x1ac / 4] == 0 && s->regs[0x1d4 / 4] == 0;

    /* D/F outer110second, independently captured. */
    bool douter110_second = offset == 0x100 && value == 0x11000000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_outer110_step == ARRAY_SIZE(s1_boot_phy_outer110_second_setup) + 1 &&
        previous == 0x01000000 && s->regs[0x1b8 / 4] == 1 &&
        s->regs[0x140 / 4] == 0x10 && s->regs[0x188 / 4] == 0x03e0ffff &&
        s->regs[0x104 / 4] == 0x789a3ce0 && s->regs[0x108 / 4] == 0x710e4a56 &&
        s->regs[0xd8 / 4] == 0x0e71b1a9 && s->regs[0xdc / 4] == 0x8764c232 &&
        s->regs[0x12c / 4] == 0 && s->regs[0x1c8 / 4] == 0x114 &&
        s->regs[0x148 / 4] == 0 && s->regs[0x1a0 / 4] == 0 &&
        s->regs[0x1ac / 4] == 0 && s->regs[0x1d4 / 4] == 0;

    /* New2D00 has no intervening same-bank write after second2CD0.
     * Its result belongs to this independent fixture chain, never47F8. */
    bool outer340 = offset == 0x100 && value == 0x34000000 &&
        s->cal_fixture_enabled && ce_bank &&
        s->cal_outer110_second_done && previous == 0x01000000 &&
        s->regs[0x1b8 / 4] == 1 && s->regs[0x140 / 4] == 0x10 &&
        s->regs[0x188 / 4] == 0x03e0ffff && s->regs[0x1c8 / 4] == 0x114 &&
        s->regs[0x148 / 4] == 0 && s->regs[0x1a0 / 4] == 0 &&
        s->regs[0x1ac / 4] == 0 && s->regs[0x1d4 / 4] == 0;

    /* D/F terminal outer340 follows its independent second110. */
    bool douter340 = offset == 0x100 && value == 0x34000000 &&
        s->cal_fixture_enabled && df_bank &&
        s->cal_outer110_second_done && previous == 0x01000000 &&
        s->regs[0x1b8 / 4] == 1 && s->regs[0x140 / 4] == 0x10 &&
        s->regs[0x188 / 4] == 0x03e0ffff && s->regs[0x1c8 / 4] == 0x114 &&
        s->regs[0x148 / 4] == 0 && s->regs[0x1a0 / 4] == 0 &&
        s->regs[0x1ac / 4] == 0 && s->regs[0x1d4 / 4] == 0;

    bool tail6203 = offset == 0x8360 && value == 0xff006203 &&
        s->cal_fixture_enabled &&
        s->cal_tail6203_step == ARRAY_SIZE(s1_boot_phy_tail6203_setup) + 1 &&
        !(s->regs[0x8364 / 4] & 1);

    bool tail6203_second = offset == 0x8360 && value == 0xff006203 &&
        s->cal_fixture_enabled &&
        s->cal_tail6203_second_step == S1_TAIL6203_SECOND_SETUP_WRITES + 1 &&
        !(s->regs[0x8364 / 4] & 1);

    unsigned tail_index = s->cal_tail_loop_index;
    bool tail_loop = tail_index && offset == 0x8360 &&
        value == s1_boot_phy_tail_loop_command(tail_index) &&
        s->cal_tail_loop_writes ==
            s1_boot_phy_tail_loop_setup_writes(tail_index) &&
        s->cal_tail_mode_armed && !(s->regs[0x8364 / 4] & 1) &&
        s->regs[0x100 / 4] == 0x24000003 &&
        s->regs[0x8250 / 4] == 1 && s->regs[0x1c0 / 4] == 0x010483e0;

    if (tail6203_second || tail_loop) {
        unsigned next = tail6203_second ? 2 : tail_index + 1;

        s->cal_tail_loop_index = next < S1_TAIL_COMMAND_COUNT ? next : 0;
        s->cal_tail_loop_writes = 0;
    } else if (tail_index) {
        bool ack = offset == 0x8364 && value == 1 && (previous & 1);

        if (offset == 0x8360 ||
            s->cal_tail_loop_writes >= s1_boot_phy_tail_loop_setup_writes(tail_index) ||
            (s->cal_tail_loop_writes == 0 && !ack)) {
            s->cal_tail_loop_index = 0;
            s->cal_tail_loop_writes = 0;
        } else {
            s->cal_tail_loop_writes++;
        }
    }
    s->cal_tail_mode_armed = s->cal_tail_loop_index && offset == 0x19c &&
                             previous == 0x01000927 && value == 0x927;

    if (tail6203) {
        s->cal_tail_owned = true;
        s->cal_tail6203_second_step = 1;
    } else if (s->cal_tail6203_second_step) {
        unsigned index = s->cal_tail6203_second_step - 1;

        s->cal_tail6203_second_step =
            s1_boot_phy_match_second_tail6203(index, offset, value) ?
            index + 2 : 0;
    }
    if (s->cal_tail6203_step) {
        unsigned index = s->cal_tail6203_step - 1;

        s->cal_tail6203_step = index < ARRAY_SIZE(s1_boot_phy_tail6203_setup) &&
            offset == s1_boot_phy_tail6203_setup[index].offset &&
            value == s1_boot_phy_tail6203_setup[index].value ? index + 2 : 0;
    }

    if (s->cal_dround16_step) {
        unsigned index = s->cal_dround16_step - 1;

        s->cal_dround16_step = index < ARRAY_SIZE(s1_boot_phy_dround16_setup) &&
            offset == s1_boot_phy_dround16_setup[index].offset &&
            value == s1_boot_phy_dround16_setup[index].value ? index + 2 : 0;
    }

    if (s->cal_dround17_step) {
        unsigned index = s->cal_dround17_step - 1;

        s->cal_dround17_step = index < ARRAY_SIZE(s1_boot_phy_dround17_setup) &&
            offset == s1_boot_phy_dround17_setup[index].offset &&
            value == s1_boot_phy_dround17_setup[index].value ? index + 2 : 0;
    }

    if (s->cal_dround18_step) {
        unsigned index = s->cal_dround18_step - 1;

        s->cal_dround18_step = index < ARRAY_SIZE(s1_boot_phy_dround18_setup) &&
            offset == s1_boot_phy_dround18_setup[index].offset &&
            value == s1_boot_phy_dround18_setup[index].value ? index + 2 : 0;
    }

    if (s->cal_dround19_step) {
        unsigned index = s->cal_dround19_step - 1;

        s->cal_dround19_step = index < ARRAY_SIZE(s1_boot_phy_dround19_setup) &&
            offset == s1_boot_phy_dround19_setup[index].offset &&
            value == s1_boot_phy_dround19_setup[index].value ? index + 2 : 0;
    }

    if (s->cal_dround20_step) {
        unsigned index = s->cal_dround20_step - 1;

        s->cal_dround20_step = index < ARRAY_SIZE(s1_boot_phy_dround20_setup) &&
            offset == s1_boot_phy_dround20_setup[index].offset &&
            value == s1_boot_phy_dround20_setup[index].value ? index + 2 : 0;
    }

    if (s->cal_dround21_step) {
        unsigned index = s->cal_dround21_step - 1;

        s->cal_dround21_step = index < ARRAY_SIZE(s1_boot_phy_dround21_setup) &&
            offset == s1_boot_phy_dround21_setup[index].offset &&
            value == s1_boot_phy_dround21_setup[index].value ? index + 2 : 0;
    }

    if (s->cal_dround22_step) {
        unsigned index = s->cal_dround22_step - 1;

        s->cal_dround22_step = index < ARRAY_SIZE(s1_boot_phy_dround22_setup) &&
            offset == s1_boot_phy_dround22_setup[index].offset &&
            value == s1_boot_phy_dround22_setup[index].value ? index + 2 : 0;
    }

    if (s->cal_dround23_step) {
        unsigned index = s->cal_dround23_step - 1;

        s->cal_dround23_step = index < ARRAY_SIZE(s1_boot_phy_dround23_setup) &&
            offset == s1_boot_phy_dround23_setup[index].offset &&
            value == s1_boot_phy_dround23_setup[index].value ? index + 2 : 0;
    }

    if (s->cal_dround24_step) {
        unsigned index = s->cal_dround24_step - 1;

        s->cal_dround24_step = index < ARRAY_SIZE(s1_boot_phy_dround24_setup) &&
            offset == s1_boot_phy_dround24_setup[index].offset &&
            value == s1_boot_phy_dround24_setup[index].value ? index + 2 : 0;
    }

    if (s->cal_dround25_step) {
        unsigned index = s->cal_dround25_step - 1;

        s->cal_dround25_step = index < ARRAY_SIZE(s1_boot_phy_dround25_setup) &&
            offset == s1_boot_phy_dround25_setup[index].offset &&
            value == s1_boot_phy_dround25_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_dround15_step) {
        unsigned index = s->cal_dround15_step - 1;

        s->cal_dround15_step = index < ARRAY_SIZE(s1_boot_phy_dround15_setup) &&
            offset == s1_boot_phy_dround15_setup[index].offset &&
            value == s1_boot_phy_dround15_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_dround14_step) {
        unsigned index = s->cal_dround14_step - 1;

        s->cal_dround14_step = index < ARRAY_SIZE(s1_boot_phy_dround14_setup) &&
            offset == s1_boot_phy_dround14_setup[index].offset &&
            value == s1_boot_phy_dround14_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_dround13_step) {
        unsigned index = s->cal_dround13_step - 1;

        s->cal_dround13_step = index < ARRAY_SIZE(s1_boot_phy_dround13_setup) &&
            offset == s1_boot_phy_dround13_setup[index].offset &&
            value == s1_boot_phy_dround13_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_dround12_step) {
        unsigned index = s->cal_dround12_step - 1;

        s->cal_dround12_step = index < ARRAY_SIZE(s1_boot_phy_dround12_setup) &&
            offset == s1_boot_phy_dround12_setup[index].offset &&
            value == s1_boot_phy_dround12_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_dround11_step) {
        unsigned index = s->cal_dround11_step - 1;

        s->cal_dround11_step = index < ARRAY_SIZE(s1_boot_phy_dround11_setup) &&
            offset == s1_boot_phy_dround11_setup[index].offset &&
            value == s1_boot_phy_dround11_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_dround10_step) {
        unsigned index = s->cal_dround10_step - 1;

        s->cal_dround10_step = index < ARRAY_SIZE(s1_boot_phy_dround10_setup) &&
            offset == s1_boot_phy_dround10_setup[index].offset &&
            value == s1_boot_phy_dround10_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_dround9_step) {
        unsigned index = s->cal_dround9_step - 1;

        s->cal_dround9_step = index < ARRAY_SIZE(s1_boot_phy_dround9_setup) &&
            offset == s1_boot_phy_dround9_setup[index].offset &&
            value == s1_boot_phy_dround9_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_dfpost340_step) {
        unsigned index = s->cal_dfpost340_step - 1;

        s->cal_dfpost340_step = index < ARRAY_SIZE(s1_boot_phy_post340_setup) &&
            offset == s1_boot_phy_post340_setup[index].offset &&
            value == s1_boot_phy_post340_setup[index].value ? index + 2 : 0;
    }
    s->cal_dlate110_done = false;
    if (s->cal_dlate110_step) {
        unsigned step = s->cal_dlate110_step;

        s->cal_dlate110_step = step <= 3 && offset == 0x80a0 &&
            value == (step == 2 ? 0 : 0x10000000) ? step + 1 : 0;
    }
    s->cal_d308_done = false;
    if (s->cal_d308_step) {
        unsigned index = s->cal_d308_step - 1;

        s->cal_d308_step = index < ARRAY_SIZE(s1_boot_phy_post110_setup) &&
            offset == s1_boot_phy_post110_setup[index].offset &&
            value == s1_boot_phy_post110_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_d110_step) {
        unsigned index = s->cal_d110_step - 1;

        s->cal_d110_step = index < ARRAY_SIZE(s1_boot_phy_post500_setup) &&
            offset == s1_boot_phy_post500_setup[index].offset &&
            value == s1_boot_phy_post500_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_d500_mode0_step) {
        unsigned index = s->cal_d500_mode0_step - 1;

        s->cal_d500_mode0_step = index < ARRAY_SIZE(s1_boot_phy_d500_mode0_setup) &&
            offset == s1_boot_phy_d500_mode0_setup[index].offset &&
            value == s1_boot_phy_d500_mode0_setup[index].value ? index + 2 : 0;
    }
    s->cal_outer110_second_done = false;
    if (s->cal_outer110_step) {
        unsigned index = s->cal_outer110_step - 1;

        s->cal_outer110_step = index < ARRAY_SIZE(s1_boot_phy_outer110_second_setup) &&
            offset == s1_boot_phy_outer110_second_setup[index].offset &&
            value == s1_boot_phy_outer110_second_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_outer309_step) {
        unsigned index = s->cal_outer309_step - 1;

        s->cal_outer309_step = index < ARRAY_SIZE(s1_boot_phy_outer110_setup) &&
            offset == s1_boot_phy_outer110_setup[index].offset &&
            value == s1_boot_phy_outer110_setup[index].value ? index + 2 : 0;
    }
    s->cal_outer308_done = false;
    if (s->cal_scan_exit_step) {
        unsigned index = s->cal_scan_exit_step - 1;

        s->cal_scan_exit_step = index < ARRAY_SIZE(s1_boot_phy_scan_exit_setup) &&
            offset == s1_boot_phy_scan_exit_setup[index].offset &&
            value == s1_boot_phy_scan_exit_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_scan309_index) {
        static const hwaddr offsets[] = { 0x80a0, 0x80a0, 0x80a0,
                                          0x12c, 0x12c, 0xd0, 0xd0 };
        unsigned step = s->cal_scan309_step;
        unsigned limit = scan309_index == 22 ? 5 : ARRAY_SIZE(offsets);
        uint32_t expected = (step == 0 || step == 2) ? 0x10000000 :
            step == 4 ? 6 : step == 5 ? 0x0960e001 | (scan309_index << 4) : 0;

        if (step < limit && offset == offsets[step] && value == expected) {
            s->cal_scan309_step++;
        } else {
            s->cal_scan309_index = 0;
            s->cal_scan309_step = 0;
        }
    }
    if (s->cal_scan_terminal_step) {
        unsigned index = s->cal_scan_terminal_step - 1;

        s->cal_scan_terminal_step =
            index < ARRAY_SIZE(s1_boot_phy_scan_terminal_setup) &&
            offset == s1_boot_phy_scan_terminal_setup[index].offset &&
            value == s1_boot_phy_scan_terminal_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_round_index) {
        static const hwaddr offsets[] = { 0x12c, 0x12c, 0x12c,
                                          0x1c8, 0x12c, 0x1c8 };
        unsigned step = s->cal_round_step;
        uint32_t expected = step == 1 ? 6 : step == 4 ? 7 :
            (step == 3 || step == 5) ? 5 + (round_index << 4) : 0;

        if (step < ARRAY_SIZE(offsets) && offset == offsets[step] &&
            value == expected) {
            s->cal_round_step++;
        } else {
            s->cal_round_index = 0;
            s->cal_round_step = 0;
        }
    }
    if (s->cal_post340_step) {
        unsigned index = s->cal_post340_step - 1;

        s->cal_post340_step =
            index < ARRAY_SIZE(s1_boot_phy_post340_setup) &&
            offset == s1_boot_phy_post340_setup[index].offset &&
            value == s1_boot_phy_post340_setup[index].value ? index + 2 : 0;
    }
    s->cal_late110_done = false;
    if (s->cal_post309_step) {
        unsigned step = s->cal_post309_step;

        s->cal_post309_step = step <= 3 && offset == 0x80a0 &&
            value == (step == 2 ? 0 : 0x10000000) ? step + 1 : 0;
    }
    s->cal_post308_done = false;
    if (s->cal_post110_step) {
        unsigned index = s->cal_post110_step - 1;

        s->cal_post110_step =
            index < ARRAY_SIZE(s1_boot_phy_post110_setup) &&
            offset == s1_boot_phy_post110_setup[index].offset &&
            value == s1_boot_phy_post110_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_post500_step) {
        unsigned index = s->cal_post500_step - 1;

        /* Any missing, reordered or extra write consumes this live chain.
         * A restored backing tuple cannot recover its authorization. */
        s->cal_post500_step =
            index < ARRAY_SIZE(s1_boot_phy_post500_setup) &&
            offset == s1_boot_phy_post500_setup[index].offset &&
            value == s1_boot_phy_post500_setup[index].value ? index + 2 : 0;
    }
    if (s->cal_mode0_done &&
        ((offset == 0x104 && value != s1_boot_phy_cal_selector(s)) ||
         (offset == 0x8080 && value != 0x01000000) ||
         (offset == 0x8084 && value != 0x02020202 && value != 0x00020202) ||
         (offset == 0x11c && value != 0x41000601 && value != 0x41000603) ||
         (offset == 0x14c && value != 3) ||
         (offset == 0x134 && value != 0x10000) ||
         (offset == 0x8c14 && value != 0) || offset == 0xa4 ||
         offset == 0x124 || offset == 0x128)) {
        s->cal_mode0_done = false;
    }
    if ((s->cal_next_eligible || s->cal_next_armed) &&
        ((offset == 0x104 && value != 0 && value != s1_boot_phy_cal_selector(s)) ||
         (offset == 0x8c14 && value != 0 && value != 1) ||
         (offset == 0x8080 && value != 0x01000000) ||
         (offset == 0x8084 && value != 0x02020202) ||
         offset == 0x124 || offset == 0x128)) {
        s->cal_next_eligible = false;
        s->cal_next_armed = false;
    }
    if (cal_restart || next_restart || post_mode0 || d500 || f500 || post110 || d110 || f110 || d308 || f308 || d309 || f309 || dlate110 || flate110 || d340 || f340 || df_round308_first || dround308next || dround308point10 || dround308point11 || dround308point12 || dround308point13 || dround308point14 || dround308point15 || dround308point16 || dround308point17 || dround308point18 || dround308point19 || dround308point20 || dround308point21 || dround308point22 || dround308point23 || dround308point24 || dround308point25 ||
        post308 || post309 || late110 || post340 || round308 || round_next ||
        scan309 || dscan309 || scan309_next || dscan309_next || outer308 || douter308 || outer309 || douter309 || outer110 || douter110 ||
        outer110_second || douter110_second || outer340 || douter340) {
        /* Fixture-only hypotheses for actual42C8/4454 bit28-clear polls.
         * The second restart additionally needs the intervening initial
         * training, third A4, new148 arm and exactCC1 setup below. */
        stored &= ~0x10000000u;
    } else if (offset == 0x8364) {
        /* The command helper writes1 after completion. Model only bit0 W1C;
         * other guest writes cannot synthesize a command completion. */
        stored = previous & ~((uint32_t)value & 1u);
    } else if (offset == 0x8360) {
        /* This new fixture request consumes old ready even when denied.
         * A previous whitelisted command must not satisfy its fresh poll. */
        if (s->cal_fixture_enabled &&
            (value == 0xff000b0e || value == 0xff006203 ||
             (value == 0xff00e203 && s->cal_tail_owned))) {
            s->regs[0x8364 / 4] &= ~1u;
        }
        /* Exact commands observed in the real loader2 trace, through
         * FF00AA28; unknown commands never generate ready. */
        if (value == 0xff00000d || value == 0xff00c401 ||
            value == 0xff002402 ||
            (value == 0xff00e203 && !s->cal_tail_owned) ||
            value == 0xff00250b || value == 0xff00540c ||
            value == 0xdf000316 || value == 0xff00400d ||
            value == 0xff00060e || value == 0xff00000f ||
            value == 0xff000014 || value == 0xff00aa20 ||
            value == 0xff00aa28 || scan0e || dscan0e || tail6203 ||
            tail6203_second || tail_loop) {
            s->regs[0x8364 / 4] |= 1;
        }
    } else if (offset == 0xa4) {
        /* Mode0 first A4 hypothesis from actual 4168/4178 writes and the
         * 418C bit0-clear poll; the calibrated second A4 is admitted only
         * in the explicit fixture with the exact observed4258/42A0 state.
         * These synchronous responses make no physical timing claim. */
        bool calibrated = s1_boot_phy_cal_tuple(s);
        bool next_eligible = s->cal_next_eligible;

        s->cal_restart_armed = false;
        s->cal_next_eligible = false;
        s->cal_next_armed = false;
        if (value == 1 && s->regs[0x8c14 / 4] == 1 &&
            (s->regs[0xcc / 4] & 0x10000000u) &&
            s->regs[0x100 / 4] == 0x10010000 &&
            s->regs[0x8080 / 4] == 0x01000000 &&
            s->regs[0x8084 / 4] == 0x02020202 &&
            (s->regs[0x104 / 4] == 0 || calibrated)) {
            stored = 0;
            s->cal_restart_armed = calibrated;
            s->cal_next_armed = next_eligible &&
                s->regs[0x104 / 4] == 0 &&
                s->regs[0xcc / 4] == 0x10000004 &&
                s1_boot_phy_cal_center(s, false);
        }
    } else if (s->cal_fixture_enabled && offset == 0x128) {
        /* Synthetic period is device-owned even before arming. Guest writes
         * retain their low configuration bits without inventing a period. */
        stored = (stored & ~S1_BOOT_PHY_CAL_PERIOD_MASK) |
            (previous & S1_BOOT_PHY_CAL_PERIOD_MASK);
    } else if (s->cal_fixture_enabled && offset == 0x148) {
        /* The sample and post-mode0 low2 result are device-owned only in
         * this opt-in fixture; direct writes cannot manufacture either. */
        stored = (stored & ~(S1_BOOT_PHY_CAL_SAMPLE_MASK | 3u)) |
            (previous & (S1_BOOT_PHY_CAL_SAMPLE_MASK | 3u));
    } else if (offset == 0xcc) {
        /* Training completion is device-owned; preserve only bit28 here. */
        stored = (stored & ~0x10000000u) | (previous & 0x10000000u);
    } else if (offset == 0x8c18 || offset == 0x160) {
        /* Device-owned completion: guest writes cannot seed ready. */
        stored = s->regs[offset / 4];
    } else if (offset == 0x170) {
        /* Bits 2/3 are device completion, not guest-writable ready bits. */
        stored &= ~0xcu;
        if (value == 2 && s->regs[0x1cc / 4] == 0x03011000) {
            /* Actual writes at 7b101624/1634; 1648 waits for bit3 SET. */
            stored |= 8;
        } else if (value == 1 && s->regs[0x1cc / 4] == 0x03021000) {
            /* Dynamic phy-stage1 reaches 7b1016a0 with mask=expected=4. */
            stored |= 4;
        }
    }
    if (s->cal_fixture_enabled && offset == 0x100) {
        /* Actual4854/485C checks100.low2 after340 completion. In this
         * explicit software fixture these result bits are device-owned:
         * an arbitrary guest write cannot synthesize the successful result.
         * Unknown/new requests clear it. No physical ownership is claimed. */
        stored &= ~3u;
        if (post340 || outer340 || d340 || douter340 || f340) {
            stored |= 3u;
        }
    }
    s->regs[offset / 4] = stored;
    if (offset == 0x100) {
        /* Mode0 hypothesis from the actual 40C4/40D4/40E8 writes and
         * 413C bit28 wait. Unknown starts cannot leave completion ready. */
        s->regs[0xcc / 4] = (s->regs[0xcc / 4] & ~0x10000000u) |
            ((value == 0x10010000 && s->regs[0x8080 / 4] == 0x01000000 &&
              s->regs[0x8084 / 4] == 0x02020202 && s->regs[0x104 / 4] == 0)
             ? 0x10000000u : 0);
    } else if (offset == 0x94) {
        /* Explicit experiment, not proven hardware semantics: the observed
         * phase2 -> +74=0x10 -> +94=0 release precedes the +8c18 wait.
         * Only this configured actual write generates that one completion. */
        s->regs[0x8c18 / 4] = (value == 0 &&
            s->regs[0x74 / 4] == 0x10 &&
            s->regs[0x1cc / 4] == 0x03021000 &&
            (s->regs[0x170 / 4] & 4)) ? 1 : 0;
    } else if (offset == 0x8c40) {
        /* Mode0-only hypothesis from phy-8c18 dynamic evidence: +8240 write,
         * then actual 0x80000000 -> 0 pulse, then +160 waits for bits 0/1.
         * Mode1 skips this pulse, so this is not a universal PHY contract. */
        s->regs[0x160 / 4] = (previous == 0x80000000 && value == 0 &&
            (s->regs[0x8c18 / 4] & 1)) ? 3 : 0;
    }
    s1_boot_phy_cal_write(s, offset, value);
    if (scan0e || dscan0e) {
        s->cal_scan_exit_step = 1;
    }
    if (offset == 0x100) {
        /* Only the captured calibrated clear then one initial training
         * start may lead to the separately observed third-A4 setup. */
        s->cal_next_eligible = cal_restart || next_initial;
        s->cal_outer308_done = outer308 || douter308;
        s->cal_outer309_step = (outer309 || douter309) ? 1 : 0;
        s->cal_outer110_step = (outer110 || douter110) ? 1 : 0;
        s->cal_outer110_second_done = outer110_second || douter110_second;
        s->cal_mode0_done = next_restart;
        s->cal_d500_mode0_step = next_restart &&
            (s->bank == 0x7c3d || s->bank == 0x7c3f) ? 1 : 0;
        s->cal_d110_step = (d500 || f500) ? 1 : 0;
        s->cal_d308_step = (d110 || f110) ? 1 : 0;
        s->cal_d308_done = d308 || f308;
        s->cal_dlate110_step = (d309 || f309) ? 1 : 0;
        s->cal_dlate110_done = dlate110 || flate110;
        s->cal_dfpost340_step = (d340 || f340) ? 1 : 0;
        s->cal_tail6203_step = (outer340 || douter340) ? 1 : 0;
        s->cal_dround10_step = dround308next ? 1 : 0;
        s->cal_dround11_step = dround308point10 ? 1 : 0;
        s->cal_dround12_step = dround308point11 ? 1 : 0;
        s->cal_dround13_step = dround308point12 ? 1 : 0;
        s->cal_dround14_step = dround308point13 ? 1 : 0;
        s->cal_dround15_step = dround308point14 ? 1 : 0;
        s->cal_dround16_step = dround308point15 ? 1 : 0;
        s->cal_dround17_step = dround308point16 ? 1 : 0;
        s->cal_dround18_step = dround308point17 ? 1 : 0;
        s->cal_dround19_step = dround308point18 ? 1 : 0;
        s->cal_dround20_step = dround308point19 ? 1 : 0;
        s->cal_dround21_step = dround308point20 ? 1 : 0;
        s->cal_dround22_step = dround308point21 ? 1 : 0;
        s->cal_dround23_step = dround308point22 ? 1 : 0;
        s->cal_dround24_step = dround308point23 ? 1 : 0;
        s->cal_dround25_step = dround308point24 ? 1 : 0;
        s->cal_dround9_step = df_round308_first ? 1 : 0;
        if (d500 || f500) {
            s->regs[0x148 / 4] |= 3u;
        }
        if (post_mode0) {
            s->regs[0x148 / 4] |= 3u;
            s->cal_post500_step = 1;
        }
        if (post110) {
            s->cal_post110_step = 1;
        }
        s->cal_post308_done = post308;
        s->cal_late110_done = late110;
        s->cal_post340_step = post340 ? 1 : 0;
        s->cal_round_index = round308 ? 9 :
            (round_next && round_index < 25 ? round_index + 1 : 0);
        s->cal_round_step = 0;
        s->cal_scan_terminal_step = (round_next && round_index == 25) ||
            dround308point25 ? 1 : 0;
        s->cal_scan309_index = (scan309 || dscan309) ? 1 :
            ((scan309_next || dscan309_next) ? scan309_index + 1 : 0);
        s->cal_scan309_step = 0;
        if (post309) {
            s->cal_post309_step = 1;
        }
    }
    stored = s->regs[offset / 4];
    if (s->trace_count++ < (s->cal_fixture_enabled ? 8192 : 1024) ||
        (s->cal_fixture_enabled && (offset == 0x8360 || offset == 0x8364))) {
        fprintf(stderr, "s1boot: phy bank=%04x offset=%04x write=%08x readback=%08x\n",
                s->bank, (unsigned)offset, (uint32_t)value, stored);
    }
}

static const MemoryRegionOps s1_boot_phy_ops = {
    .read = s1_boot_phy_read,
    .write = s1_boot_phy_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid.min_access_size = 4,
    .valid.max_access_size = 4,
};

static void s1_boot_phy_init(S1BootPHY *s, Object *owner, MemoryRegion *sysmem)
{
    unsigned i;
    bool cal_fixture_enabled =
        g_strcmp0(g_getenv("S1_BOOT_PHY_CAL_FIXTURE"), "1") == 0;

    for (i = 0; i < S1_BOOT_PHY_BANKS; i++) {
        S1BootPHYBank *bank = &s->banks[i];
        bank->bank = 0x7c3c + i;
        bank->cal_fixture_enabled = cal_fixture_enabled;
        bank->cal_fixture_armed = false;
        bank->cal_restart_armed = false;
        bank->cal_next_eligible = false;
        bank->cal_next_armed = false;
        bank->cal_mode0_done = false;
        bank->cal_d500_mode0_step = 0;
        bank->cal_d110_step = 0;
        bank->cal_d308_step = 0;
        bank->cal_d308_done = false;
        bank->cal_dlate110_step = 0;
        bank->cal_dlate110_done = false;
        bank->cal_dfpost340_step = 0;
        bank->cal_tail6203_step = 0;
        bank->cal_tail6203_second_step = 0;
        bank->cal_tail_loop_index = 0;
        bank->cal_tail_loop_writes = 0;
        bank->cal_tail_mode_armed = false;
        bank->cal_tail_owned = false;
        bank->cal_dround9_step = 0;
        bank->cal_dround10_step = 0;
        bank->cal_dround11_step = 0;
        bank->cal_dround12_step = 0;
        bank->cal_dround13_step = 0;
        bank->cal_dround14_step = 0;
        bank->cal_dround15_step = 0;
        bank->cal_dround16_step = 0;
        bank->cal_dround17_step = 0;
        bank->cal_dround18_step = 0;
        bank->cal_dround19_step = 0;
        bank->cal_dround20_step = 0;
        bank->cal_dround21_step = 0;
        bank->cal_dround22_step = 0;
        bank->cal_dround23_step = 0;
        bank->cal_dround24_step = 0;
        bank->cal_dround25_step = 0;
        bank->cal_post500_step = 0;
        bank->cal_post110_step = 0;
        bank->cal_post308_done = false;
        bank->cal_post309_step = 0;
        bank->cal_late110_done = false;
        bank->cal_post340_step = 0;
        bank->cal_round_index = 0;
        bank->cal_round_step = 0;
        bank->cal_scan_terminal_step = 0;
        bank->cal_scan309_index = 0;
        bank->cal_scan309_step = 0;
        bank->cal_scan_exit_step = 0;
        bank->cal_outer308_done = false;
        bank->cal_outer309_step = 0;
        bank->cal_outer110_step = 0;
        bank->cal_outer110_second_done = false;
        memory_region_init_io(&bank->region, owner, &s1_boot_phy_ops, bank,
                              "s1-boot.phy", S1_BOOT_PHY_SIZE);
        memory_region_add_subregion(sysmem, (hwaddr)bank->bank << 16,
                                    &bank->region);
    }
}
#endif
