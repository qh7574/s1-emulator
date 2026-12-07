/* Experimental native S1 PCIe transport, explicitly enabled by S1_PCIE=1. */
#ifndef HW_ARM_S1_PCIE_H
#define HW_ARM_S1_PCIE_H
#include "hw/boards.h"
#include "hw/qdev-core.h"
void s1_pcie_board_init(MachineState *machine, DeviceState *gic);
#endif
