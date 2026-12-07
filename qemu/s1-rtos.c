/* Panasonic DC-S1 / MC892 native profile for the shared RTOS research board.
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * This selects verified S1 memory separation, not a complete S1 SoC model.
 * Firmware and all synthetic external responses remain explicit inputs.
 */
#include "qemu/osdep.h"
#include "hw/boards.h"
#include "qemu/module.h"
#include "s1_rtos_profile.h"

static void s1_rtos_machine_class_init(ObjectClass *oc, void *data)
{
    MachineClass *mc = MACHINE_CLASS(oc);

    mc->desc = "Panasonic S1 RTOS SMP research machine (partial, MC892)";
    mc->default_ram_id = "s1-rtos.ram";
    /* Stock S1 assigns PCI bus address zero inside its >4 GiB CPU aperture. */
    mc->pci_allow_0_address = true;
}

static const TypeInfo s1_rtos_machine_type = {
    .name = TYPE_S1_RTOS_MACHINE,
    .parent = MACHINE_TYPE_NAME("s5-rtos"),
    .class_init = s1_rtos_machine_class_init,
};

static void s1_rtos_machine_register_types(void)
{
    type_register_static(&s1_rtos_machine_type);
}

type_init(s1_rtos_machine_register_types)
