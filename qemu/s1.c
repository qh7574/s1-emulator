/*
 * Panasonic S1 (DC-S1 / MC892) Linux-half research machine.
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Reconstructed for QEMU 9.2 from the surviving S1 firmware evidence and the
 * ship DTB (memory@82000000).  This models only the Linux-side CPU and the
 * small set of peripherals the DTB actually describes:
 *
 *   0x70001000 GIC distributor / 0x70002000 GIC CPU interface
 *   0x7f02a000 SP804 timers (irq 24/25)
 *   0x7f050000 PL011 UART (irq 53)
 *  0x82000000 32 MiB Linux RAM (kernel is loaded by QEMU at +0x10000)
 *  0x80400000 13 MiB auxiliary RAM that backs the bootargs slram regions
 *            slram0,0x80400000,+0x00300000  (rootfs1)
 *            slram1,0x80700000,+0x00A00000  (rootfs2)
 *
 * Everything else in 0x70000000-0x7fffffff and the 0x80000000-0x81ffffff hole
 * is a logged research stub: reads return 0, writes are ignored.  This is not
 * a model of the camera SoC, it is a boot harness for the Linux half.
 */
#include "qemu/osdep.h"
#include "qapi/error.h"
#include "qemu/log.h"
#include "qemu/units.h"
#include "exec/address-spaces.h"
#include "hw/boards.h"
#include "hw/sysbus.h"
#include "hw/arm/boot.h"
#include "hw/char/pl011.h"
#include "hw/intc/arm_gic.h"
#include "hw/qdev-properties.h"
#include "hw/loader.h"
#include "sysemu/sysemu.h"
#include "target/arm/cpu-qom.h"

typedef struct S1Stub {
    uint64_t base;
    unsigned count;
} S1Stub;

typedef struct S1MachineState {
    MachineState parent_obj;
    struct arm_boot_info boot;
    MemoryRegion aux_ram;
    MemoryRegion unknown_mmio;
    MemoryRegion unknown_gap;
    MemoryRegion ipc_stub;
    S1Stub mmio_stub;
    S1Stub gap_stub;
} S1MachineState;

#define TYPE_S1_MACHINE MACHINE_TYPE_NAME("s1-linux")
OBJECT_DECLARE_SIMPLE_TYPE(S1MachineState, S1_MACHINE)

static uint64_t s1_stub_read(void *opaque, hwaddr offset, unsigned size)
{
    S1Stub *s = opaque;

    if (s->count++ < 256) {
        qemu_log_mask(LOG_UNIMP,
                      "S1_UNMODELED read addr=0x%08" HWADDR_PRIx
                      " size=%u result=0\n", s->base + offset, size);
    }
    return 0;
}

static void s1_stub_write(void *opaque, hwaddr offset, uint64_t value,
                          unsigned size)
{
    S1Stub *s = opaque;

    if (s->count++ < 256) {
        qemu_log_mask(LOG_UNIMP,
                      "S1_UNMODELED write addr=0x%08" HWADDR_PRIx
                      " size=%u value=0x%" PRIx64 " ignored\n",
                      s->base + offset, size, value);
    }
}

static const MemoryRegionOps s1_stub_ops = {
    .read = s1_stub_read,
    .write = s1_stub_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid.min_access_size = 1,
    .valid.max_access_size = 4,
};

static void s1_init(MachineState *machine)
{
    S1MachineState *s = S1_MACHINE(machine);
    MemoryRegion *sysmem = get_system_memory();
    Object *cpuobj = object_new(machine->cpu_type);
    DeviceState *gic, *timer;
    SysBusDevice *gicbus, *timerbus;

    object_property_set_bool(cpuobj, "has_el3", false, &error_fatal);
    object_property_set_bool(cpuobj, "has_el2", false, &error_fatal);
    object_property_set_int(cpuobj, "reset-cbar", 0x70000000, &error_fatal);
    qdev_realize(DEVICE(cpuobj), NULL, &error_fatal);

    /* Main Linux RAM: memory@82000000, 32 MiB, per the ship DTB. */
    memory_region_add_subregion(sysmem, 0x82000000, machine->ram);

    /* Auxiliary RAM holding the two slram rootfs images (see above). */
    memory_region_init_ram_nomigrate(&s->aux_ram, OBJECT(machine),
                                     "s1.aux-ram", 0x00d00000, &error_fatal);
    memory_region_add_subregion(sysmem, 0x80400000, &s->aux_ram);

    /* Unmodeled camera-SoC register space, logged not fatal. */
    s->mmio_stub.base = 0x70000000;
    memory_region_init_io(&s->unknown_mmio, OBJECT(machine), &s1_stub_ops,
                          &s->mmio_stub, "s1.unmodeled-mmio", 0x10000000);
    memory_region_add_subregion_overlap(sysmem, 0x70000000,
                                        &s->unknown_mmio, -100);

    /* 0x80000000-0x81ffffff hole below main RAM: same treatment. */
    s->gap_stub.base = 0x80000000;
    memory_region_init_io(&s->unknown_gap, OBJECT(machine), &s1_stub_ops,
                          &s->gap_stub, "s1.unmodeled-gap", 0x02000000);
    memory_region_add_subregion_overlap(sysmem, 0x80000000,
                                        &s->unknown_gap, -100);

    /* pvc ipc register block described by the DTB at 0x02680000. */
    memory_region_init_ram_nomigrate(&s->ipc_stub, OBJECT(machine),
                                     "s1.ipc-register-stub", 0x10000,
                                     &error_fatal);
    memory_region_add_subregion(sysmem, 0x02680000, &s->ipc_stub);

    /* S1 NAND controller research model (opt-in: S1_NAND=1).  The register
     * file at 0x70021000 was recovered from 03_program; see s1_nand.c. */
    if (g_getenv("S1_NAND")) {
        DeviceState *nand = qdev_new("s1-nand");

        sysbus_realize_and_unref(SYS_BUS_DEVICE(nand), &error_fatal);
        sysbus_mmio_map(SYS_BUS_DEVICE(nand), 0, 0x70021000);
    }

    /* Same GIC shape the S5 firmware needs; harmless for the Linux half. */
    gic = qdev_new(TYPE_ARM_GIC);
    qdev_prop_set_uint32(gic, "revision", 2);
    qdev_prop_set_uint32(gic, "num-cpu", 4);
    qdev_prop_set_uint32(gic, "num-irq", 448);
    qdev_prop_set_bit(gic, "has-security-extensions", false);
    qdev_prop_set_bit(gic, "has-virtualization-extensions", false);
    gicbus = SYS_BUS_DEVICE(gic);
    sysbus_realize_and_unref(gicbus, &error_fatal);
    sysbus_mmio_map(gicbus, 0, 0x70001000);
    sysbus_mmio_map(gicbus, 1, 0x70002000);
    sysbus_connect_irq(gicbus, 0, qdev_get_gpio_in(DEVICE(cpuobj), ARM_CPU_IRQ));
    sysbus_connect_irq(gicbus, 4, qdev_get_gpio_in(DEVICE(cpuobj), ARM_CPU_FIQ));
    sysbus_connect_irq(gicbus, 8, qdev_get_gpio_in(DEVICE(cpuobj), ARM_CPU_VIRQ));
    sysbus_connect_irq(gicbus, 12, qdev_get_gpio_in(DEVICE(cpuobj), ARM_CPU_VFIQ));

    pl011_create(0x7f050000, qdev_get_gpio_in(gic, 53), serial_hd(0));

    timer = qdev_new("sp804");
    qdev_prop_set_uint32(timer, "freq0", 27000000);
    qdev_prop_set_uint32(timer, "freq1", 27000000);
    timerbus = SYS_BUS_DEVICE(timer);
    sysbus_realize_and_unref(timerbus, &error_fatal);
    sysbus_mmio_map(timerbus, 0, 0x7f02a000);
    /* IRQ 0 is the combined line; IRQ 2 is timer1 (the S5 SP804 patch adds
     * the two individual outputs).  Both DTB interrupts are wired. */
    sysbus_connect_irq(timerbus, 0, qdev_get_gpio_in(gic, 24));
    sysbus_connect_irq(timerbus, 2, qdev_get_gpio_in(gic, 25));

    s->boot.ram_size = 0x02000000;
    s->boot.loader_start = 0x82000000;
    s->boot.board_id = -1;
    s->boot.gic_cpu_if_addr = 0x70002000;
    arm_load_kernel(ARM_CPU(cpuobj), machine, &s->boot);
}

static void s1_machine_class_init(ObjectClass *oc, void *data)
{
    MachineClass *mc = MACHINE_CLASS(oc);

    mc->desc = "Panasonic S1 Linux research machine (partial)";
    mc->init = s1_init;
    mc->max_cpus = 1;
    mc->default_cpu_type = ARM_CPU_TYPE_NAME("cortex-a7");
    mc->default_ram_size = 32 * MiB;
    mc->default_ram_id = "s1.ram";
    mc->ignore_memory_transaction_failures = false;
}

static const TypeInfo s1_machine_type = {
    .name = TYPE_S1_MACHINE,
    .parent = TYPE_MACHINE,
    .instance_size = sizeof(S1MachineState),
    .class_init = s1_machine_class_init,
};

static void s1_machine_register_types(void)
{
    type_register_static(&s1_machine_type);
}

type_init(s1_machine_register_types)
