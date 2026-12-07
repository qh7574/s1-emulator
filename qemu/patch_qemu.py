#!/usr/bin/env python3
"""Recreate the S1 firmware research patches on a pristine QEMU 9.2.4 tree.

The source provenance and research limits are recorded in docs/SOURCES.md.
The patches are textual
and idempotent: every hunk is skipped when its replacement text is already
present, and the script refuses to guess when an anchor is missing or not
unique.

Also installs the machine models:
    hw/arm/s1.c          -> new s1-linux machine
    hw/arm/s5.c          -> s5-linux (from the s5-emulator research tree)
    hw/arm/s5-rtos.c     -> s5-rtos firmware machine
    hw/arm/s5-rtc-peer.c -> s5 SPI3 RTC/backup register peer
    hw/arm/board-setup.h -> board setup blob used by s5-linux

Usage: patch_qemu.py <qemu-source-dir> [--upstream <s5-emulator/qemu dir>]
"""
import argparse
import os
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_UPSTREAM = HERE.parent / "_deps" / "s5-qemu"

MACHINE_FILES = [
    "s5.c",
    "s5-rtos.c",
    "s5-rtc-peer.c",
    "board-setup.h",
]

LOCAL_MACHINE_FILES = ["s1.c", "s1-rtos.c", "s1_rtos_profile.h", "s1_pcie.c", "s1_pcie.h", "s1_ssp_peer.c", "s1_ssp_peer.h", "s1_nand.c", "s1_boot_remap.h", "s1_boot_ddr.h", "s1_boot_phy.h", "s1_boot_apu.h", "s1_apu_runtime_fixture.h"]

MESON_ANCHOR = "system_ss.add(when: 'CONFIG_VEXPRESS', if_true: files('vexpress.c'))\n"
MESON_ADD = (
    MESON_ANCHOR
    + "system_ss.add(when: 'CONFIG_VEXPRESS', if_true: files('s5.c'))\n"
    + "system_ss.add(when: 'CONFIG_VEXPRESS', if_true: files('s5-rtos.c'))\n"
    + "system_ss.add(when: 'CONFIG_VEXPRESS', if_true: files('s5-rtc-peer.c'))\n"
    + "system_ss.add(when: 'CONFIG_VEXPRESS', if_true: files('s1.c'))\n"
    + "system_ss.add(when: 'CONFIG_VEXPRESS', if_true: files('s1_ssp_peer.c'))\n"
)

L = chr(10)

PATCHES = [
    (
        'hw/arm/s5-rtos.c',
        'S1 native profile] shared profile helpers',
        '#include "qemu/osdep.h"\n',
        '#include "qemu/osdep.h"\n'
        '#include "s1_rtos_profile.h" /* [S1 native profile] shared profile helpers */\n',
    ),
    (
        'hw/arm/s5-rtos.c',
        'S1 native profile] truthful RAM layout',
        r'''static char *s5_rtos_ram_layout(Object *obj, Error **errp)
{
    MachineState *machine = MACHINE(obj);
    return g_strdup_printf(
        "{\"scope\":\"experimental firmware address-space backing\","
        "\"physical_camera_capacity_verified\":false,\"backing_bytes\":%"
        PRIu64 ",\"low_alias\":{\"base\":0,\"size\":%" PRIu64
        "},\"high_alias\":{\"base\":2147483648,\"size\":%" PRIu64
        "},\"low_0x40000000_to_0x7fffffff_is_dram\":false}",
        (uint64_t)machine->ram_size,
        (uint64_t)MIN(machine->ram_size, 1 * GiB),
        (uint64_t)machine->ram_size);
}
''',
        r'''static char *s5_rtos_ram_layout(Object *obj, Error **errp)
{
    /* [S1 native profile] truthful RAM layout, including legacy S5 opt-ins. */
    MachineState *machine = MACHINE(obj);
    bool split = s1_rtos_split_high_ram(obj);
    bool highmem = s1_rtos_linux_highmem(obj);

    return g_strdup_printf(
        "{\"scope\":\"experimental firmware address-space backing\","
        "\"profile\":\"%s\",\"physical_camera_capacity_verified\":false,"
        "\"backing_bytes\":%" PRIu64
        ",\"low_alias\":{\"base\":0,\"size\":%" PRIu64
        "},\"high_alias\":{\"base\":2147483648,\"size\":%" PRIu64
        ",\"aliases_low\":%s},\"linux_highmem\":{\"enabled\":%s,"
        "\"base\":8321499136,\"size\":%" PRIu64
        "},\"low_0x40000000_to_0x7fffffff_is_dram\":false}",
        s1_rtos_native_profile(obj) ? "s1-rtos" : "s5-rtos",
        (uint64_t)machine->ram_size,
        (uint64_t)MIN(machine->ram_size, 1 * GiB),
        (uint64_t)machine->ram_size,
        split ? "false" : "true", highmem ? "true" : "false",
        highmem ? (uint64_t)(128 * MiB) : UINT64_C(0));
}
''',
    ),
    (
        'hw/arm/s5-rtos.c',
        'S1 research harness] auxiliary detect state',
        '    bool inactive_inputs;\n',
        '    bool s1_aux_detect_released; /* [S1 research harness] auxiliary detect state */\n'
        '    bool inactive_inputs;\n',
    ),
    (
        'hw/arm/s5-rtos.c',
        'S1 research harness] auxiliary detect accessors',
        'static uint64_t s5_rtos_unknown_read(void *opaque, hwaddr offset, unsigned size)\n',
        '/* [S1 research harness] auxiliary detect accessors. Original 2d29d0\n'
        ' * and 2d358a sample two active-low detect inputs. Physical labels are\n'
        ' * unconfirmed; this is an explicit external electrical test profile. */\n'
        'static bool s1_get_aux_detect_released(Object *obj, Error **errp)\n'
        '{\n'
        '    return S5_RTOS_MACHINE(obj)->s1_aux_detect_released;\n'
        '}\n'
        'static void s1_set_aux_detect_released(Object *obj, bool value, Error **errp)\n'
        '{\n'
        '    S5_RTOS_MACHINE(obj)->s1_aux_detect_released = value;\n'
        '}\n'
        '\n'
        'static uint64_t s5_rtos_unknown_read(void *opaque, hwaddr offset, unsigned size)\n',
    ),
    (
        'hw/arm/s5-rtos.c',
        'S1 research harness] auxiliary detect reads',
        '    uint64_t value = 0;\n'
        '    unsigned i;\n'
        '\n',
        '    uint64_t value = 0;\n'
        '    unsigned i;\n'
        '\n'
        '    /* [S1 research harness] auxiliary detect reads. No guest state,\n'
        '     * protocol responses, callbacks or IRQs are generated here. */\n'
        '    if (s->s1_aux_detect_released && offset >= 0x0f082000 &&\n'
        '        offset < 0x0f082008 &&\n'
        '        offset + size <= ((offset & ~(hwaddr)3) + 4)) {\n'
        '        value = (UINT64_C(16) >> ((offset & 3) * 8)) &\n'
        '                ((UINT64_C(1) << (size * 8)) - 1);\n'
        '        s5_rtos_record_unknown(s, offset, size, false, value);\n'
        '        return value;\n'
        '    }\n'
        '\n',
    ),
    (
        'hw/arm/s5-rtos.c',
        'S1 research harness] auxiliary detect property',
        '    object_class_property_add_bool(oc, "inactive-inputs",\n',
        '    /* [S1 research harness] auxiliary detect property; default false. */\n'
        '    object_class_property_add_bool(oc, "s1-aux-detect-released",\n'
        '        s1_get_aux_detect_released, s1_set_aux_detect_released);\n'
        '    object_class_property_add_bool(oc, "inactive-inputs",\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] keyboard idle input state",
        '    bool inactive_inputs;\n',
        '    bool s1_key_inputs_idle; /* [S1 research harness] keyboard idle input state */\n'
        '    bool inactive_inputs;\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] keyboard ADC idle values",
        '                    adc->results[channel] = adc->index == 0 && channel == 11 ?\n'
        '                        adc->machine->adc11_sample : 0;\n',
        '                    /* [S1 research harness] keyboard ADC idle values.\n'
        '                     * Stock 2e2830 samples these seven key ladders.\n'
        '                     * 4095 is an explicit test value outside their\n'
        '                     * pressed ranges, not a measured camera voltage.\n'
        '                     * Preserve startup bank0/channel11 and all others. */\n'
        '                    static const uint32_t key_channels[] = {0x28, 0x4b, 1};\n'
        '                    adc->results[channel] =\n'
        '                        adc->machine->s1_key_inputs_idle &&\n'
        '                        (key_channels[adc->index] & (1U << channel)) ? 0xfff :\n'
        '                        adc->index == 0 && channel == 11 ?\n'
        '                        adc->machine->adc11_sample : 0;\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] keyboard idle accessors",
        'static uint64_t s5_rtos_unknown_read(void *opaque, hwaddr offset, unsigned size)\n',
        '/* [S1 research harness] keyboard idle accessors. Explicit electrical\n'
        ' * test profile; CENTER retains its independent input property. */\n'
        'static bool s1_get_key_inputs_idle(Object *obj, Error **errp)\n'
        '{\n'
        '    return S5_RTOS_MACHINE(obj)->s1_key_inputs_idle;\n'
        '}\n'
        'static void s1_set_key_inputs_idle(Object *obj, bool value, Error **errp)\n'
        '{\n'
        '    S5_RTOS_MACHINE(obj)->s1_key_inputs_idle = value;\n'
        '}\n\n'
        'static uint64_t s5_rtos_unknown_read(void *opaque, hwaddr offset, unsigned size)\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] keyboard idle GPIO reads",
        '    uint64_t value = 0;\n    unsigned i;\n\n',
        '    uint64_t value = 0;\n    unsigned i;\n\n'
        '    /* [S1 research harness] keyboard idle GPIO reads. Stock 2e2a90\n'
        '     * reads 7f081038 bit4 active low (full shutter); 2e2762 reads\n'
        '     * 7f08040c bit4 active low (AF/AE lock). Stock 2e2904 tests\n'
        '     * 7f08106c for the ISO ladder fallback. No other pad changes. */\n'
        '    if (s->s1_key_inputs_idle &&\n'
        '        ((offset >= 0x0f081038 && offset + size <= 0x0f08103c) ||\n'
        '         (offset >= 0x0f08040c && offset + size <= 0x0f080410) ||\n'
        '         (offset >= 0x0f08106c && offset + size <= 0x0f081070))) {\n'
        '        value = (UINT64_C(16) >> ((offset & 3) * 8)) &\n'
        '                ((UINT64_C(1) << (size * 8)) - 1);\n'
        '        s5_rtos_record_unknown(s, offset, size, false, value);\n'
        '        return value;\n'
        '    }\n\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] keyboard idle property",
        '    object_class_property_add_bool(oc, "inactive-inputs",\n',
        '    /* [S1 research harness] keyboard idle property. */\n'
        '    object_class_property_add_bool(oc, "s1-key-inputs-idle",\n'
        '        s1_get_key_inputs_idle, s1_set_key_inputs_idle);\n'
        '    object_class_property_add_bool(oc, "inactive-inputs",\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] Linux highmem state",
        '    MemoryRegion high_alias;\n',
        '    MemoryRegion high_alias;\n'
        '    MemoryRegion s1_linux_highmem; /* [S1 research harness] Linux highmem state */\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] Linux highmem bank",
        '    memory_region_add_subregion(sysmem, 0x80000000, &s->high_alias);\n',
        '    memory_region_add_subregion(sysmem, 0x80000000, &s->high_alias);\n'
        '    /* [S1 research harness] Linux highmem bank. Stock S1 DTB declares\n'
        '     * memory@1F0000000, reg=<1 f0000000 0 08000000>. The native\n'
        '     * kernel allocates pages here; absent backing causes a10 abort.\n'
        '     * Explicit opt-in, independent backing, exact DTB bank size. */\n'
        '    if (s1_rtos_linux_highmem(OBJECT(machine))) {\n'
        '        memory_region_init_ram_nomigrate(&s->s1_linux_highmem,\n'
        '            OBJECT(machine), "s1-rtos.linux-highmem", 128 * MiB, &error_fatal);\n'
        '        memory_region_add_subregion(sysmem, UINT64_C(0x1f0000000),\n'
        '                                    &s->s1_linux_highmem);\n'
        '    }\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] PCIe PHY status state",
        '    bool inactive_inputs;\n',
        '    uint32_t s1_pcie_phy_status; /* [S1 research harness] PCIe PHY status state */\n'
        '    bool inactive_inputs;\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] PCIe PHY status accessors",
        'static uint64_t s5_rtos_unknown_read(void *opaque, hwaddr offset, unsigned size)\n',
        '/* [S1 research harness] PCIe PHY status accessors. Experimental external\n'
        ' * input, not link training or a verified hardware status bit layout.\n'
        ' * Stock S1 Linux c01b017c loops on physical 7f0f0010 == 0. */\n'
        'static void s1_get_pcie_phy_status(Object *obj, Visitor *v,\n'
        '    const char *name, void *opaque, Error **errp)\n'
        '{\n'
        '    uint32_t value = S5_RTOS_MACHINE(obj)->s1_pcie_phy_status;\n'
        '    visit_type_uint32(v, name, &value, errp);\n'
        '}\n'
        'static void s1_set_pcie_phy_status(Object *obj, Visitor *v,\n'
        '    const char *name, void *opaque, Error **errp)\n'
        '{\n'
        '    uint32_t value;\n'
        '    if (visit_type_uint32(v, name, &value, errp)) {\n'
        '        S5_RTOS_MACHINE(obj)->s1_pcie_phy_status = value;\n'
        '    }\n'
        '}\n\n'
        'static uint64_t s5_rtos_unknown_read(void *opaque, hwaddr offset, unsigned size)\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] PCIe PHY status read",
        '    uint64_t value = 0;\n    unsigned i;\n\n',
        '    uint64_t value = 0;\n    unsigned i;\n\n'
        '    /* [S1 research harness] PCIe PHY status read. Default zero retains\n'
        '     * unknown MMIO behavior. No IRQ, link partner, or automatic ready. */\n'
        '    if (offset >= 0x0f0f0010 && offset + size <= 0x0f0f0014) {\n'
        '        value = ((uint64_t)s->s1_pcie_phy_status >>\n'
        '                 ((offset - 0x0f0f0010) * 8)) &\n'
        '                ((UINT64_C(1) << (size * 8)) - 1);\n'
        '        s5_rtos_record_unknown(s, offset, size, false, value);\n'
        '        return value;\n'
        '    }\n\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] PCIe PHY status property",
        '    object_class_property_add_bool(oc, "inactive-inputs",\n',
        '    /* [S1 research harness] PCIe PHY status property. */\n'
        '    object_class_property_add(oc, "s1-pcie-phy-status", "uint32",\n'
        '        s1_get_pcie_phy_status, s1_set_pcie_phy_status, NULL, NULL);\n'
        '    object_class_property_add_bool(oc, "inactive-inputs",\n',
    ),
    (
        "hw/arm/s5-rtos.c",
        "S1 research harness] independent Linux RAM",
        '    memory_region_init_alias(&s->high_alias, OBJECT(machine),\n'
        '                             "s5-rtos.ram-high-alias", machine->ram, 0,\n'
        '                             machine->ram_size);\n',
        '    /* [S1 research harness] independent Linux RAM.\n'
        '     * S1 service-mode evidence distinguishes 0x80400000 rootfs from\n'
        '     * 0x00400000 RTOS code. The S5 alias corrupts live S1 code when\n'
        '     * the stock firmware loads rootfs1. Explicit opt-in preserves\n'
        '     * the default S5 mapping; backing size is an experiment setting,\n'
        '     * not a claim about physical camera capacity. */\n'
        '    if (s1_rtos_split_high_ram(OBJECT(machine))) {\n'
        '        memory_region_init_ram_nomigrate(&s->high_alias, OBJECT(machine),\n'
        '            "s1-rtos.independent-linux-ram", machine->ram_size, &error_fatal);\n'
        '    } else {\n'
        '        memory_region_init_alias(&s->high_alias, OBJECT(machine),\n'
        '            "s5-rtos.ram-high-alias", machine->ram, 0, machine->ram_size);\n'
        '    }\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] CENTER input state",
        '    bool inactive_inputs;\n',
        '    bool inactive_inputs;\n'
        '    bool s1_center_key_released; /* [S1 research harness] CENTER input state */\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] CENTER input accessors",
        'static uint64_t s5_rtos_unknown_read(void *opaque, hwaddr offset, unsigned size)\n',
        '/* [S1 research harness] CENTER input accessors. Explicit external key\n'
        ' * level only; no IRQs, UI calls, or automatic key sequences. */\n'
        'static bool s1_get_center_released(Object *obj, Error **errp)\n'
        '{\n'
        '    return S5_RTOS_MACHINE(obj)->s1_center_key_released;\n'
        '}\n'
        'static void s1_set_center_released(Object *obj, bool value, Error **errp)\n'
        '{\n'
        '    S5_RTOS_MACHINE(obj)->s1_center_key_released = value;\n'
        '}\n\n'
        'static uint64_t s5_rtos_unknown_read(void *opaque, hwaddr offset, unsigned size)\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] CENTER pad read",
        '    uint64_t value = 0;\n    unsigned i;\n\n',
        '    uint64_t value = 0;\n    unsigned i;\n\n'
        '    /* [S1 research harness] CENTER pad read. Original S1 sampler\n'
        '     * 0x2e35e4 reads 0x7f082814 bit4 active low. Its runtime-verified\n'
        '     * mapping is raw0x1000 -> logical0x10. Other pads stay unknown.\n'
        '     * Default false preserves the prior zero placeholder. */\n'
        '    if (offset >= 0x0f082814 && offset + size <= 0x0f082818) {\n'
        '        return ((s->s1_center_key_released ? UINT64_C(16) : 0) >>\n'
        '                ((offset - 0x0f082814) * 8)) &\n'
        '               ((UINT64_C(1) << (size * 8)) - 1);\n'
        '    }\n\n',
    ),
    (
        "hw/arm/s5-rtos.c", "S1 research harness] CENTER input property",
        '    object_class_property_add_bool(oc, "inactive-inputs",\n',
        '    /* [S1 research harness] CENTER input property. */\n'
        '    object_class_property_add_bool(oc, "s1-center-key-released",\n'
        '                                   s1_get_center_released, s1_set_center_released);\n'
        '    object_class_property_add_bool(oc, "inactive-inputs",\n',
    ),
    # ------------------------------------------------------------------
    # 1. Seed FPU access state at reset.
    #    QEMU snapshots CPACR/FPEXC into the TB flags when translating, so
    #    firmware that enables the FPU and uses it inside the same basic
    #    block is rejected as an unallocated access.  arm_emulate_firmware_reset
    #    is not reached on the -M none path, so seed it here instead.
    # ------------------------------------------------------------------
    (
        "target/arm/cpu.c",
        "S1 research harness] seed FPU access at reset",
        "    env->vfp.xregs[ARM_VFP_MVFR2] = cpu->isar.mvfr2;\n",
        "    env->vfp.xregs[ARM_VFP_MVFR2] = cpu->isar.mvfr2;\n"
        "    /* [S1 research harness] seed FPU access at reset: the S1 firmware\n"
        "     * enables the FPU and uses it inside one translated block. */\n"
        "    env->vfp.xregs[ARM_VFP_FPEXC] |= 1 << 30;\n"
        "    env->cp15.cpacr_el1 |= 0xf << 20;\n",
    ),
    # ------------------------------------------------------------------
    # 2. Never let NSACR gate CPACR writes (non-secure firmware owns CP10/11).
    # ------------------------------------------------------------------
    (
        "target/arm/helper.c",
        "S1 research harness] gate dropped",
        "    /*\n"
        "     * For A-profile AArch32 EL3 (but not M-profile secure mode), if NSACR.CP10\n"
        "     * is 0 then CPACR.{CP11,CP10} ignore writes and read as 0b00.\n"
        "     */\n"
        "    if (arm_feature(env, ARM_FEATURE_EL3) && !arm_el_is_aa64(env, 3) &&\n"
        "        !arm_is_secure(env) && !extract32(env->cp15.nsacr, 10, 1)) {\n",
        "    /*\n"
        "     * For A-profile AArch32 EL3 (but not M-profile secure mode), if NSACR.CP10\n"
        "     * is 0 then CPACR.{CP11,CP10} ignore writes and read as 0b00.\n"
        "     *\n"
        "     * [S1 research harness] gate dropped: the S1 firmware runs non-secure\n"
        "     * and must be able to enable CP10/CP11 itself.\n"
        "     */\n"
        "    if (0 && arm_feature(env, ARM_FEATURE_EL3) && !arm_el_is_aa64(env, 3) &&\n"
        "        !arm_is_secure(env) && !extract32(env->cp15.nsacr, 10, 1)) {\n",
    ),
    # ------------------------------------------------------------------
    # 3. Log CPACR writes (kept from the original investigation build).
    # ------------------------------------------------------------------
    (
        "target/arm/helper.c",
        "[s1dbg] cpacr_write",
        "static void cpacr_write(CPUARMState *env, const ARMCPRegInfo *ri,\n"
        "                        uint64_t value)\n"
        "{\n",
        "static void cpacr_write(CPUARMState *env, const ARMCPRegInfo *ri,\n"
        "                        uint64_t value)\n"
        "{\n"
        "    fprintf(stderr, \"[s1dbg] cpacr_write %08\" PRIx64 \"\\n\", value);\n",
    ),
    # ------------------------------------------------------------------
    # 4. Preserve QEMU's VFP exception checks. Linux lazy context restore
    #    requires EN=0 to trap; migrate the old unconditional bypass too.
    # ------------------------------------------------------------------
    (
        "target/arm/tcg/translate-vfp.c",
        "bool vfp_access_check(DisasContext *s)\n"
        "{\n"
        "    if (arm_dc_feature(s, ARM_FEATURE_M)) {\n"
        "        return vfp_access_check_m(s, false);\n"
        "    } else {\n"
        "        return vfp_access_check_a(s, false);\n"
        "    }\n"
        "}\n",
        "bool vfp_access_check(DisasContext *s)\n"
        "{\n"
        "    /* [S1 research harness] disable lazy VFP trapping: the S1 firmware\n"
        "     * assumes VFP is usable once CPACR is programmed. */\n"
        "    return true;\n"
        "    if (arm_dc_feature(s, ARM_FEATURE_M)) {\n"
        "        return vfp_access_check_m(s, false);\n"
        "    } else {\n"
        "        return vfp_access_check_a(s, false);\n"
        "    }\n"
        "}\n",
        "bool vfp_access_check(DisasContext *s)\n"
        "{\n"
        "    if (arm_dc_feature(s, ARM_FEATURE_M)) {\n"
        "        return vfp_access_check_m(s, false);\n"
        "    } else {\n"
        "        return vfp_access_check_a(s, false);\n"
        "    }\n"
        "}\n",
    ),
    # ------------------------------------------------------------------
    # 5. ERET T-bit heuristic: the firmware returns from handlers to Thumb
    #    code with SPSR.T clear.  Detect the Thumb prologue at the target
    #    address and restore the bit (documented as S1_ERET_T).
    # ------------------------------------------------------------------
    (
        "target/arm/tcg/op_helper.c",
        "S1 research harness] eret T-bit heuristic",
        "    mask = aarch32_cpsr_valid_mask(env->features, &env_archcpu(env)->isar);\n"
        "    cpsr_write(env, val, mask, CPSRWriteExceptionReturn);\n",
        "    /* [S1 research harness] eret T-bit heuristic (opt-in: S1_ERET_T=1).\n"
        "     * Linux returns must not be rewritten, so it stays off by default.\n"
        "     * handlers return to Thumb code with SPSR.T clear.  Recognize common Thumb prologues\n"
        "     * at the return address and restore T. */\n"
        "    if (getenv(\"S1_ERET_T\") && !(val & CPSR_T) && !(env->regs[15] & 1)) {\n"
        "        uint16_t hw = cpu_lduw_code(env, env->regs[15]);\n"
        "        if ((hw & 0xff00) == 0xb500 || hw == 0x4770 ||\n"
        "            (hw & 0xfff0) == 0xe920 || (hw & 0xf800) == 0x4800 ||\n"
        "            (hw & 0xff00) == 0x4c00) {\n"
        "            fprintf(stderr, \"[s1dbg] eret fix T @pc=%08\" PRIx32\n"
        "                    \" hw=%04x spsr=%08\" PRIx32 \"\\n\",\n"
        "                    (uint32_t)env->regs[15], hw, val);\n"
        "            val |= CPSR_T;\n"
        "        }\n"
        "    }\n"
        "    mask = aarch32_cpsr_valid_mask(env->features, &env_archcpu(env)->isar);\n"
        "    cpsr_write(env, val, mask, CPSRWriteExceptionReturn);\n",
    ),
    (
        "target/arm/tcg/op_helper.c",
        "S1 research harness] preserve ARM push on exception return",
        "        if ((hw & 0xff00) == 0xb500 || hw == 0x4770 ||\n"
        "            (hw & 0xfff0) == 0xe920 || (hw & 0xf800) == 0x4800 ||\n"
        "            (hw & 0xff00) == 0x4c00) {\n",
        "        /* [S1 research harness] preserve ARM push on exception return. */\n"
        "        uint32_t arm_insn = cpu_ldl_code(env, env->regs[15]);\n"
        "        bool arm_push = (arm_insn & 0xffff0000U) == 0xe92d0000U;\n"
        "\n"
        "        if (!arm_push &&\n"
        "            ((hw & 0xff00) == 0xb500 || hw == 0x4770 ||\n"
        "             (hw & 0xfff0) == 0xe920 || (hw & 0xf800) == 0x4800 ||\n"
        "             (hw & 0xff00) == 0x4c00)) {\n",
    ),
    # ------------------------------------------------------------------
    # MMU-enabled Linux returns must not fetch a target before CPSR restore.
    # Demand paging may leave that target absent; a helper-time fetch faults
    # in the old mode and can recursively corrupt the exception stack.
    # Keep the firmware workaround confined to its MMU-off environment.
    # ------------------------------------------------------------------
    (
        "target/arm/tcg/op_helper.c",
        "S1 research harness] restrict eret heuristic to MMU off",
        '    if (getenv("S1_ERET_T") && !(val & CPSR_T) && !(env->regs[15] & 1)) {\n',
        '    /* [S1 research harness] restrict eret heuristic to MMU off. */\n'
        '    if (getenv("S1_ERET_T") &&\n'
        '        !(env->cp15.sctlr_el[1] & SCTLR_M) &&\n'
        '        !(val & CPSR_T) && !(env->regs[15] & 1)) {\n',
    ),
    # ------------------------------------------------------------------
    # 6. helper.c needs exec/cpu_ldst.h for the two cpu_ld*_code() calls.
    # ------------------------------------------------------------------
    (
        "target/arm/helper.c",
        "S1 research harness] cpu_ld*_code",
        '#include "exec/exec-all.h"\n',
        '#include "exec/exec-all.h"\n'
        '#include "exec/cpu_ldst.h" /* [S1 research harness] cpu_ld*_code */\n',
    ),
    # ------------------------------------------------------------------
    # 7. MMU-off alignment checks abort on the firmware's unaligned accesses;
    #    QEMU treats all RAM as Device memory there.
    # ------------------------------------------------------------------
    (
        "target/arm/tcg/hflags.c",
        "S1 research harness] no MMU-off alignment trap",
        "static bool aprofile_require_alignment(CPUARMState *env, int el, uint64_t sctlr)\n"
        "{\n"
        "#ifdef CONFIG_USER_ONLY\n"
        "    return false;\n"
        "#else\n",
        "static bool aprofile_require_alignment(CPUARMState *env, int el, uint64_t sctlr)\n"
        "{\n"
        "#ifdef CONFIG_USER_ONLY\n"
        "    return false;\n"
        "#else\n"
        "    /* [S1 research harness] no MMU-off alignment trap: with the MMU\n"
        "     * off QEMU maps RAM as Device memory and would otherwise reject\n"
        "     * the firmware's unaligned accesses. */\n"
        "    return false;\n",
    ),
    # ------------------------------------------------------------------
    # 8. Log unallocated encodings (firmware diagnostics).
    # ------------------------------------------------------------------
    (
        "target/arm/tcg/translate.c",
        "[s1dbg] UNDEF",
        "void unallocated_encoding(DisasContext *s)\n"
        "{\n",
        "void unallocated_encoding(DisasContext *s)\n"
        "{\n"
        "    if (getenv(\"S1_LOG_UNDEF\")) {\n"
        "        fprintf(stderr, \"[s1dbg] UNDEF pc=%08\" PRIx32 \" len=%d\\n\",\n"
        "                (uint32_t)s->pc_curr, curr_insn_len(s));\n"
        "    }\n",
    ),
    # ------------------------------------------------------------------
    # 9. Exception log (firmware diagnostics; S1_LOG_EXC).
    # ------------------------------------------------------------------
    (
        "target/arm/helper.c",
        "[s1dbg] exc=",
        "void arm_log_exception(CPUState *cs)\n"
        "{\n",
        "void arm_log_exception(CPUState *cs)\n"
        "{\n"
        "    if (getenv(\"S1_LOG_EXC\")) {\n"
        "        ARMCPU *lcpu = ARM_CPU(cs);\n"
        "        CPUARMState *lenv = &lcpu->env;\n"
        "        fprintf(stderr, \"[s1dbg] exc=%d cpu=%d pc=%08\" PRIx32\n"
        "                \" lr=%08\" PRIx32 \" cpsr=%08\" PRIx32\n"
        "                \" spsr=%08\" PRIx32 \"\\n\",\n"
        "                cs->exception_index, cs->cpu_index,\n"
        "                (uint32_t)lenv->regs[15], (uint32_t)lenv->regs[14],\n"
        "                lenv->uncached_cpsr, lenv->spsr);\n"
        "    }\n",
    ),
    # ------------------------------------------------------------------
    # 10. Optional "VFP trap as service" skip hook.  The S1 loader raises
    #     UDEF on non-canonical FPSCR encodings; when S1_SKIP_VFP_TRAP is
    #     set, treat the instruction as a no-op instead of entering the
    #     UNDEF handler.  Off by default (the firmware never needed it once
    #     the T-bit fix was in place).
    # ------------------------------------------------------------------
    (
        "target/arm/helper.c",
        "S1 research harness] managed-fpu",
        "static void arm_cpu_do_interrupt_aarch32(CPUState *cs)\n"
        "{\n"
        "    ARMCPU *cpu = ARM_CPU(cs);\n"
        "    CPUARMState *env = &cpu->env;\n",
        "static void arm_cpu_do_interrupt_aarch32(CPUState *cs)\n"
        "{\n"
        "    ARMCPU *cpu = ARM_CPU(cs);\n"
        "    CPUARMState *env = &cpu->env;\n"
        "\n"
        "    /* [S1 research harness] managed-fpu: the vendor firmware uses\n"
        "     * EXCP_UDEF as an FPSCR access service (non-canonical VMSR/VMRS\n"
        "     * encodings with CRn != 0, e.g. 0xEEE14A10).  Emulate the access\n"
        "     * and skip the instruction instead of vectoring to the handler. */\n"
        "    if (cs->exception_index == EXCP_UDEF) {\n"
        "        uint32_t s1insn, s1rt;\n"
        "\n"
        "        s1insn = cpu_ldl_code(env, env->regs[15] & ~1u);\n"
        "        if ((s1insn & 0x0fef0fff) == 0x0ee10a10) {\n"
        "            s1rt = (s1insn >> 12) & 0xf;\n"
        "            if (s1insn & (1u << 20)) {\n"
        "                /* VMRS rT, FPSCR */\n"
        "                env->regs[s1rt] = vfp_get_fpscr(env);\n"
        "            } else {\n"
        "                /* VMSR FPSCR, rT */\n"
        "                vfp_set_fpscr(env, env->regs[s1rt]);\n"
        "            }\n"
        "            if (getenv(\"S1_LOG_VFPTRAP\")) {\n"
        "                fprintf(stderr, \"[s1dbg] managed-fpu pc=%08x insn=%08x rt=%u\\n\",\n"
        "                        (unsigned)env->regs[15], (unsigned)s1insn,\n"
        "                        (unsigned)s1rt);\n"
        "            }\n"
        "            env->regs[15] += 4;\n"
        "            return;\n"
        "        }\n"
        "    }\n",
    ),
    # ------------------------------------------------------------------
    # 11. The s5-rtos machine uses a PL022 SPI master; VEXPRESS does not
    #     select it, so pull it in with the other VEXPRESS devices.
    # ------------------------------------------------------------------
    (
        "hw/arm/Kconfig",
        "select PL022 # SPI (s5-rtos)",
        "    select LAN9118\n"
        "    select PFLASH_CFI01\n",
        "    select LAN9118\n"
        "    select PFLASH_CFI01\n"
        "    select PL022 # SPI (s5-rtos)\n",
    ),
    # ------------------------------------------------------------------
    # 12. The upstream s5-rtos.c pulls in target/arm/cpu.h from common
    #     code.  Device code (hw/) is compiled with exec/poison.h active,
    #     so only the unpoisoned pieces may be used:
    #       - ARM_CPU_IRQ/FIQ/VIRQ/VFIQ line numbers -> cpu-qom.h
    #       - GTIMER_PHYS..SEC PPI indices           -> target/arm/gtimer.h
    #       - CPU_INTERRUPT_DEBUG value (0x80)       -> local alias below
    # ------------------------------------------------------------------
    (
        "hw/arm/s5-rtos.c",
        "S1 research harness] cpu.h is target-only",
        '#include "target/arm/cpu.h"' + L,
        L.join([
            '#include "target/arm/cpu-qom.h" /* [S1 research harness] cpu.h is target-only */',
            '#include "target/arm/gtimer.h"  /* [S1 research harness] GTIMER_* PPI indices */',
            '',
            '/* [S1 research harness] CPU_INTERRUPT_DEBUG alias: poisoned for device',
            ' * code (exec/poison.h) even though the value lives in exec/cpu-all.h.',
            ' * Mirror 0x0080 so the debug-stop convention keeps working. */',
            '#define S1_CPU_INTERRUPT_DEBUG 0x0080',
            '',
        ]),
    ),
    # ------------------------------------------------------------------
    # 13. Research experiment: let PL022 own DR on SSP0 so that reads see
    #     a deterministic value instead of the "peer never answers" gate.
    #     Off by default; enable with S1_SPI0_DR=1 at QEMU start.
    # ------------------------------------------------------------------
    (
        "hw/arm/s5-rtos.c",
        "S1 research harness] observation-only peer",
        "        probe->controller_region = sysbus_mmio_get_region(spibus, 0);\n"
        "        memory_region_init_io(&probe->data_gate, OBJECT(machine),\n",
        L.join([
            '        probe->controller_region = sysbus_mmio_get_region(spibus, 0);',
            '        if (i == 0 && g_getenv("S1_SSP0_PEER")) {',
            '            /* [S1 research harness] observation-only peer: logs the',
            '             * frames the firmware sends and answers 0xff (idle bus). */',
            '            DeviceState *s1peer = qdev_new("s1-ssp-peer");',
            '            object_property_add_child(OBJECT(machine), "s1-ssp0-peer",',
            '                                      OBJECT(s1peer));',
            '            ssi_realize_and_unref(s1peer, PL022(spi)->ssi, &error_fatal);',
            '            g_free(name);',
            '            continue;',
            '        }',
            '        if (i == 0 && g_getenv("S1_SPI0_DR")) {',
            '            /* [S1 research harness] experiment: no gate on SSP0 DR, so',
            '             * PL022 handles it and the RX FIFO gets zeros. */',
            '            g_free(name);',
            '            continue;',
            '        }',
            '        memory_region_init_io(&probe->data_gate, OBJECT(machine),',
            '',
        ]),
    ),
    # ------------------------------------------------------------------
    # 13b. S1 NAND controller model on the firmware machine, opt-in with
    #      S1_NAND=1 so the regression baseline is unchanged by default.
    #      Register file recovered from 03_program (see s1_nand.c).
    # ------------------------------------------------------------------
    (
        "hw/arm/s5-rtos.c",
        "S1 research harness] s1-nand device",
        "    memory_region_init_io(&s->unknown_mmio, OBJECT(machine),\n"
        "                          &s5_rtos_unknown_ops, s, \"s5-rtos.unmodeled-mmio\",\n"
        "                          0x10000000);\n"
        "    memory_region_add_subregion_overlap(sysmem, 0x70000000,\n"
        "                                        &s->unknown_mmio, -100);\n",
        "    memory_region_init_io(&s->unknown_mmio, OBJECT(machine),\n"
        "                          &s5_rtos_unknown_ops, s, \"s5-rtos.unmodeled-mmio\",\n"
        "                          0x10000000);\n"
        "    memory_region_add_subregion_overlap(sysmem, 0x70000000,\n"
        "                                        &s->unknown_mmio, -100);\n"
        "    if (g_getenv(\"S1_NAND\")) {\n"
        "        /* [S1 research harness] s1-nand device: 03_program drives the\n"
        "         * controller at 0x70021000; see hw/arm/s1_nand.c. */\n"
        "        DeviceState *s1nand = qdev_new(\"s1-nand\");\n"
        "        sysbus_realize_and_unref(SYS_BUS_DEVICE(s1nand), &error_fatal);\n"
        "        sysbus_mmio_map(SYS_BUS_DEVICE(s1nand), 0, 0x70021000);\n"
        "    }\n",
    ),
    (
        "target/arm/helper.c",
        "S1 research harness] IRQ trace",
        "static void arm_cpu_do_interrupt_aarch32(CPUState *cs)\n"
        "{\n"
        "    ARMCPU *cpu = ARM_CPU(cs);\n"
        "    CPUARMState *env = &cpu->env;\n",
        "static void arm_cpu_do_interrupt_aarch32(CPUState *cs)\n"
        "{\n"
        "    ARMCPU *cpu = ARM_CPU(cs);\n"
        "    CPUARMState *env = &cpu->env;\n"
        "\n"
        "    /* [S1 research harness] IRQ trace: prove that a device line was\n"
        "     * asserted through the GIC and taken by the CPU.  Enabled with\n"
        "     * S1_LOG_IRQ=1 in QEMU's environment. */\n"
        "    if (cs->exception_index == EXCP_IRQ && getenv(\"S1_LOG_IRQ\")) {\n"
        "        fprintf(stderr, \"[s1dbg] IRQ cpu=%d pc=%08x lr=%08x cpsr=%08x\\n\",\n"
        "                (int)cs->cpu_index, (unsigned)env->regs[15],\n"
        "                (unsigned)env->regs[14], (unsigned)cpsr_read(env));\n"
        "    }\n",
    ),
    (
        "hw/intc/arm_gic.c",
        "S1 research harness] gic_set_irq trace",
        "static void gic_set_irq(void *opaque, int irq, int level)\n"
        "{\n",
        "static void gic_set_irq(void *opaque, int irq, int level)\n"
        "{\n"
        "    /* [S1 research harness] gic_set_irq trace (S1_LOG_GIC=1). */\n"
        "    if (getenv(\"S1_LOG_GIC\")) {\n"
        "        fprintf(stderr, \"[s1dbg] gic_set_irq in=%d level=%d\\n\", irq, level);\n"
        "    }\n",
    ),
    (
        "hw/timer/arm_timer.c",
        "S1 research harness] sp804_set_irq trace",
        "static void sp804_set_irq(void *opaque, int irq, int level)\n"
        "{\n"
        "    SP804State *s = (SP804State *)opaque;\n",
        "static void sp804_set_irq(void *opaque, int irq, int level)\n"
        "{\n"
        "    SP804State *s = (SP804State *)opaque;\n"
        "    /* [S1 research harness] sp804_set_irq trace (S1_LOG_SP804=1). */\n"
        "    if (getenv(\"S1_LOG_SP804\")) {\n"
        "        fprintf(stderr, \"[s1dbg] sp804_set_irq irq=%d level=%d\\n\", irq, level);\n"
        "    }\n",
    ),
]

# Boot remapping belongs to the actual firmware machine, which is recopied
# from upstream on every build. Keep both integration and model reproducible.
PATCHES += [
    ('hw/pci-host/designware.c', '[S1 PCIe] 64-bit iATU inclusive limit',
     '    const uint64_t size   = (uint64_t)viewport->limit - base + 1;\n'
     '    const bool enabled    = viewport->cr[1] & DESIGNWARE_PCIE_ATU_ENABLE;\n',
     '    /* [S1 PCIe] 64-bit iATU inclusive limit has the same upper32 as base.\n'
     '     * Subtracting a64-bit base from the raw32-bit limit wraps above4GiB. */\n'
     '    const uint64_t limit = (base & ~UINT64_C(0xffffffff)) | viewport->limit;\n'
     '    const uint64_t size = limit >= base ? limit - base + 1 : 0;\n'
     '    const bool enabled = (viewport->cr[1] & DESIGNWARE_PCIE_ATU_ENABLE) && size;\n'),
    (
        'hw/arm/s5-rtos.c',
        'S1 research harness] boot remap include',
        '#include "exec/address-spaces.h"' + L,
        '#include "exec/address-spaces.h"' + L
        + '#include "s1_boot_remap.h" /* [S1 research harness] boot remap include */' + L
        + '#include "s1_boot_ddr.h"' + L
        + '#include "s1_boot_phy.h"' + L,
    ),
    (
        'hw/arm/s5-rtos.c',
        'S1 research harness] boot remap state',
        '    MemoryRegion pool_sram;' + L,
        '    MemoryRegion pool_sram;' + L
        + '    S1BootRemap boot_remap; /* [S1 research harness] boot remap state */' + L
        + '    S1BootDDR boot_ddr;' + L
        + '    S1BootPHY boot_phy;' + L
        + '    MemoryRegion boot_loader_sram;' + L,
    ),
    (
        'hw/arm/s5-rtos.c',
        'S1 research harness] boot remap init',
        '    memory_region_add_subregion(sysmem, 0x70028000, &s->pool_sram);' + L,
        '    memory_region_add_subregion(sysmem, 0x70028000, &s->pool_sram);' + L
        + '    if (g_strcmp0(g_getenv("S1_NAND_BOOT"), "1") == 0) {' + L
        + '        /* [S1 research harness] boot remap init: actual SRAM alias. */' + L
        + '        s1_boot_remap_init(&s->boot_remap, OBJECT(machine),' + L
        + '                           sysmem, &s->pool_sram);' + L
        + '        s1_boot_ddr_init(&s->boot_ddr, OBJECT(machine), sysmem);' + L
        + '        s1_boot_phy_init(&s->boot_phy, OBJECT(machine), sysmem);' + L
        + '        /* Stock L3 uses PL330 debug GO for NAND data transfers. */' + L
        + '        DeviceState *boot_dma = qdev_new("pl330");' + L
        + '        object_property_set_link(OBJECT(boot_dma), "memory",' + L
        + '                                 OBJECT(sysmem), &error_fatal);' + L
        + '        sysbus_realize_and_unref(SYS_BUS_DEVICE(boot_dma), &error_fatal);' + L
        + '        sysbus_mmio_map(SYS_BUS_DEVICE(boot_dma), 0, 0x7f000000);' + L
        + '        /* Body, BSS, and observed prefix scratch at 0x7b193448. */' + L
        + '        memory_region_init_ram_nomigrate(&s->boot_loader_sram,' + L
        + '            OBJECT(machine), "s1-boot.loader-sram", 0x100000, &error_fatal);' + L
        + '        memory_region_add_subregion(sysmem, 0x7b100000, &s->boot_loader_sram);' + L
        + '    }' + L,
    ),
]

PATCHES += [
    (
        "hw/arm/s5-rtos.c",
        "S1 research harness] APU bootstrap include",
        "#include \"s1_boot_phy.h\"\n",
        "#include \"s1_boot_phy.h\"\n"
        "#include \"s1_boot_apu.h\" /* [S1 research harness] APU bootstrap include */\n",
    ),
    (
        "hw/arm/s5-rtos.c",
        "S1 research harness] APU bootstrap state",
        "    MemoryRegion boot_loader_sram;\n",
        "    MemoryRegion boot_loader_sram;\n"
        "    S1BootAPU boot_apu; /* [S1 research harness] APU bootstrap state */\n",
    ),
    (
        "hw/arm/s5-rtos.c",
        "S1 research harness] APU bootstrap init",
        "    memory_region_add_subregion(sysmem, 0x7b000000, &s->coprocessor_sram);\n",
        "    memory_region_add_subregion(sysmem, 0x7b000000, &s->coprocessor_sram);\n"
        "    if (g_strcmp0(g_getenv(\"S1_APU_BOOT_FIXTURE\"), \"1\") == 0) {\n"
        "        /* [S1 research harness] APU bootstrap init */\n"
        "        s1_boot_apu_init(&s->boot_apu, OBJECT(machine), sysmem);\n"
        "    }\n",
    ),
]

PATCHES += [
    (
        'hw/arm/s5-rtos.c',
        'S1 research harness] APU runtime fixture include',
        '#include "s1_boot_apu.h" /* [S1 research harness] APU bootstrap include */\n',
        '#include "s1_boot_apu.h" /* [S1 research harness] APU bootstrap include */\n'
        '#include "s1_apu_runtime_fixture.h" /* [S1 research harness] APU runtime fixture include */\n',
    ),
    (
        'hw/arm/s5-rtos.c',
        'S1 research harness] APU runtime fixture state',
        '    S1BootAPU boot_apu;',
        '    S1APURuntimeFixture apu_runtime; /* [S1 research harness] APU runtime fixture state */\n'
        '    S1BootAPU boot_apu;',
    ),
    (
        'hw/arm/s5-rtos.c',
        'S1 research harness] APU runtime fixture init',
        '        s1_boot_apu_init(&s->boot_apu, OBJECT(machine), sysmem);',
        '        s1_boot_apu_init(&s->boot_apu, OBJECT(machine), sysmem);\n'
        '        /* [S1 research harness] APU runtime fixture init. Explicit synthetic\n'
        '         * response to stock shared ABI request, not DSP algorithms. */\n'
        '        if (g_strcmp0(g_getenv("S1_APU_RUNTIME_FIXTURE"), "1") == 0) {\n'
        '            s1_apu_runtime_fixture_init(&s->apu_runtime, &s->boot_apu,\n'
        '                                       OBJECT(machine), sysmem);\n'
        '        }',
    ),
]

try:  # optional research add-on (indirect-branch tracing)
    from patches_bx import PATCHES as _EXTRA_PATCHES

    if __import__("os").environ.get("S1_ENABLE_BX_TRACE"):
        PATCHES = PATCHES + _EXTRA_PATCHES
    else:
        # Disabled by default: the helper call sits in gen_bx(), which is
        # also used from translation-time constant paths, and QEMU crashed
        # (SIGSEGV) with it.  Re-enable only for a dedicated debug build.
        pass
except ImportError:
    pass


# Patches applied with a plain replace-all (no unique-anchor requirement).
# (rel, skip-marker, old, new, expected occurrences)
REPLACE_ALL = [
    (
        "hw/arm/s5-rtos.c",
        "S1 research harness] CPU_INTERRUPT_DEBUG alias",
        "CPU_INTERRUPT_DEBUG)",
        "S1_CPU_INTERRUPT_DEBUG)",
        2,
    ),
    (
        "target/arm/helper.c",
        "S1 research harness] managed-fpu mask",
        "(s1insn & 0x0ff00ff0) == 0x0ee00a10",
        "(s1insn & 0x0fef0fff) == 0x0ee10a10",
        1,
    ),
]


PATCHES += [
    ('hw/arm/s5-rtos.c', '[S1 PCIe] explicit transport include',
     '#include "hw/boards.h"\n',
     '#include "hw/boards.h"\n#include "s1_pcie.h" /* [S1 PCIe] explicit transport include */\n'),
    ('hw/arm/s5-rtos.c', '[S1 PCIe] explicit native transport',
     '    /* Original base table 0x06ff1188 and logical IDs 0x7c..0x80 through\n',
     '    /* [S1 PCIe] explicit native transport, off unless S1_PCIE=1. */\n'
     '    s1_pcie_board_init(machine, gic);\n\n'
     '    /* Original base table 0x06ff1188 and logical IDs 0x7c..0x80 through\n'),
    ('hw/arm/Kconfig', '[S1 PCIe] DesignWare transport',
     '    select PL022 # SPI (s5-rtos)\n',
     '    select PL022 # SPI (s5-rtos)\n'
     '    select PCI_EXPRESS_DESIGNWARE # [S1 PCIe] DesignWare transport\n'),
]


# Standard single-vector MSI is opt-in for the original S1 nvmd driver, which
# calls pci_enable_msi_range(dev, 1, 1). Keep the generic MSI-X default intact.
PATCHES += [
    ('hw/nvme/ctrl.c', '[S1 NVMe MSI] include',
     '#include "hw/pci/msix.h"\n',
     '#include "hw/pci/msix.h"\n#include "hw/pci/msi.h" /* [S1 NVMe MSI] include */\n'),
    ('hw/nvme/nvme.h', '[S1 NVMe MSI] option',
     '    bool     msix_exclusive_bar;\n',
     '    bool     msix_exclusive_bar;\n'
     '    bool     x_msi; /* [S1 NVMe MSI] option; default false */\n'),
    ('hw/nvme/ctrl.c', '[S1 NVMe MSI] property',
     '    DEFINE_PROP_UINT16("mqes", NvmeCtrl, params.mqes, 0x7ff),\n',
     '    /* [S1 NVMe MSI] property: experimental standard single-vector MSI. */\n'
     '    DEFINE_PROP_BOOL("x-msi", NvmeCtrl, params.x_msi, false),\n'
     '    DEFINE_PROP_UINT16("mqes", NvmeCtrl, params.mqes, 0x7ff),\n'),
    ('hw/nvme/ctrl.c', '[S1 NVMe MSI] init',
     '    nvme_update_msixcap_ts(pci_dev, n->conf_msix_qsize);\n\n'
     '    pcie_cap_deverr_init(pci_dev);\n',
     '    nvme_update_msixcap_ts(pci_dev, n->conf_msix_qsize);\n\n'
     '    /* [S1 NVMe MSI] init: one 64-bit message, no PCI per-vector mask. */\n'
     '    if (n->params.x_msi) {\n'
     '        if (pci_is_vf(pci_dev) || n->params.sriov_max_vfs) {\n'
     '            error_setg(errp, "x-msi does not support SR-IOV");\n'
     '            return false;\n'
     '        }\n'
     '        if (msi_init(pci_dev, 0, 1, true, false, errp) < 0) {\n'
     '            return false;\n'
     '        }\n'
     '    }\n\n'
     '    pcie_cap_deverr_init(pci_dev);\n'),
    ('hw/nvme/ctrl.c', '[S1 NVMe MSI] notify',
     '    if (~intms & n->irq_status) {\n'
     '        pci_irq_assert(pci);\n',
     '    /* [S1 NVMe MSI] notify only completed, unmasked NVMe work.\n'
     '     * MSI-X takes precedence above; MSI always uses its single vector. */\n'
     '    if (msi_enabled(pci)) {\n'
     '        pci_irq_deassert(pci);\n'
     '        if (~intms & n->irq_status) {\n'
     '            msi_notify(pci, 0);\n'
     '        }\n'
     '        return;\n'
     '    }\n\n'
     '    if (~intms & n->irq_status) {\n'
     '        pci_irq_assert(pci);\n'),
    ('hw/nvme/ctrl.c', '[S1 NVMe MSI] cleanup',
     '    memory_region_del_subregion(&n->bar0, &n->iomem);\n',
     '    msi_uninit(pci_dev); /* [S1 NVMe MSI] cleanup; safe when absent */\n'
     '    memory_region_del_subregion(&n->bar0, &n->iomem);\n'),
]


PATCHES += [
    ('hw/pci-host/designware.c', '[S1 PCIe] preserve DBI byte lanes',
     '        .min_access_size = 4,\n'
     '        .max_access_size = 4,\n'
     '        .unaligned = false,\n',
     '        /* [S1 PCIe] preserve DBI byte lanes for PCI config writes. */\n'
     '        .min_access_size = 1,\n'
     '        .max_access_size = 4,\n'
     '        .unaligned = false,\n'),
]


def apply_text_patch(src: Path, rel: str, marker: str, old: str, new: str) -> str:
    path = src / rel
    text = path.read_text()
    if (rel == "target/arm/tcg/translate-vfp.c" and
            old.startswith("bool vfp_access_check(DisasContext *s)\n{")):
        # A pristine copy in disabled code must not hide an active legacy
        # definition. Reject mixed or duplicated sources before marker-skip.
        definitions = re.findall(
            r"(?m)^\s*(?:static\s+)?bool\s+vfp_access_check\s*\([^;{}()]*\)\s*\{",
            text)
        if len(definitions) != 1:
            raise SystemExit(
                f"ERROR {rel}: VFP access definition count is {len(definitions)}, expected 1"
            )
    if marker in text:
        return "skip"
    count = text.count(old)
    if count != 1:
        raise SystemExit(
            f"ERROR {rel}: anchor for {marker!r} found {count} times, expected 1"
        )
    path.write_text(text.replace(old, new, 1))
    return "applied"


def apply_replace_all(src: Path, rel: str, marker: str, old: str, new: str,
                      expected: int) -> str:
    path = src / rel
    text = path.read_text()
    # A replacement may contain its own anchor (CPU_INTERRUPT_DEBUG).
    # Protect already replaced spans so repeat runs cannot add S1_ again.
    spans = text.split(new)
    count = sum(span.count(old) for span in spans)
    if count == 0:
        return "skip"
    if count != expected:
        raise SystemExit(
            f"ERROR {rel}: {marker!r} matched {count} times, expected {expected}"
        )
    path.write_text(new.join(span.replace(old, new) for span in spans))
    return "applied"


def install_machines(src: Path, upstream: Path) -> None:
    for name in MACHINE_FILES:
        shutil.copyfile(upstream / name, src / "hw" / "arm" / name)
    for name in LOCAL_MACHINE_FILES:
        shutil.copyfile(HERE / name, src / "hw" / "arm" / name)

    meson = src / "hw" / "arm" / "meson.build"
    text = meson.read_text()
    if "files('s1.c')" not in text:
        if text.count(MESON_ANCHOR) != 1:
            raise SystemExit("ERROR hw/arm/meson.build: vexpress anchor not unique")
        text = text.replace(MESON_ANCHOR, MESON_ADD, 1)
        print("meson: registered s1.c / s5*.c")
    for extra in ("s1_ssp_peer.c", "s1_nand.c", "s1-rtos.c", "s1_pcie.c"):
        if "files('%s')" % extra in text:
            continue
        s1line = "system_ss.add(when: 'CONFIG_VEXPRESS', if_true: files('s1.c'))"
        add = "system_ss.add(when: 'CONFIG_VEXPRESS', if_true: files('%s'))" % extra
        if text.count(s1line) != 1:
            raise SystemExit("ERROR hw/arm/meson.build: s1.c line not unique")
        text = text.replace(s1line, s1line + "\n" + add, 1)
        print("meson: registered %s" % extra)
    meson.write_text(text)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("qemu_source", type=Path)
    ap.add_argument("--upstream", type=Path, default=DEFAULT_UPSTREAM)
    args = ap.parse_args()

    src = args.qemu_source.resolve()
    for need in ("target/arm/cpu.c", "hw/arm/meson.build"):
        if not (src / need).exists():
            raise SystemExit(f"ERROR: {src} does not look like a QEMU tree")

    install_machines(src, args.upstream.resolve())
    # S1_MINIMAL_PATCHES=1 keeps only the machine/Kconfig plumbing and drops the
    # research hooks (vfp/cpacr/eret/irq tracing).  Used for A/B runs such as
    # "is the Linux init UNDEF caused by our own patches?".
    minimal = bool(os.environ.get("S1_MINIMAL_PATCHES"))
    skip_markers = [x for x in os.environ.get("S1_SKIP_MARKERS", "").split(",") if x]
    for rel, marker, old, new in PATCHES:
        if minimal and not rel.startswith("hw/"):
            print(f"{'skip(-)':8s} {rel}: {marker}")
            continue
        if any(sm in marker for sm in skip_markers):
            print(f"{'skip(m)':8s} {rel}: {marker}")
            continue
        print(f"{apply_text_patch(src, rel, marker, old, new):8s} {rel}: {marker}")
    for rel, marker, old, new, expected in REPLACE_ALL:
        print(f"{apply_replace_all(src, rel, marker, old, new, expected):8s}"
              f" {rel}: {marker}")
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
