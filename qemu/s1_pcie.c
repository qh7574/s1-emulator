/* Native S1 DesignWare transport adapter. SPDX-License-Identifier: GPL-2.0-or-later
 *
 * DBI/ELB/IRQ layout is from the original DTB and stock Linux driver. This
 * experimental adapter still uses the explicit existing PHY bench profile;
 * analogue PHY timing and removable-card electrical behavior are uncalibrated.
 * No firmware patches, storage contents, or forced software return codes.
 */
#include "qemu/osdep.h"
#include "qemu/module.h"
#include "qemu/timer.h"
#include "qemu/error-report.h"
#include "qapi/error.h"
#include "hw/sysbus.h"
#include "hw/pci/pci.h"
#include "hw/pci/pci_bridge.h"
#include "hw/pci-host/designware.h"
#include "exec/address-spaces.h"
#include "s1_rtos_profile.h"
#include "s1_pcie.h"

#define TYPE_S1_PCIE "s1-pcie-transport"
OBJECT_DECLARE_SIMPLE_TYPE(S1PcieState, S1_PCIE)

struct S1PcieState {
    SysBusDevice parent_obj;
    DesignwarePCIEHost host;
    DeviceState *gic;
    MemoryRegion elb;
    MemoryRegion aperture;
    AddressSpace outbound_memory;
    uint32_t regs[0x1000 / 4];
    QEMUTimer *training_timer;
    QEMUTimer *reset_timer;
    bool training_complete;
    bool reset_busy;
};

static PCIDevice *s1_pcie_endpoint(S1PcieState *s)
{
    PCIBus *bus = pci_bridge_get_sec_bus(&s->host.root.parent_obj);
    return pci_find_device(bus, pci_bus_num(bus), PCI_DEVFN(0, 0));
}

static bool s1_pcie_link_up(S1PcieState *s)
{
    /* Stock pvc03v_pcie_link_up reports ELB 0x464 bit8. Training state is kept
     * separately because 0x47c bit0 must stay readable as 1: every RC accessor
     * (pvc03v_pcie_readl_rc/writel_rc) calls chk_card_remove first, and that
     * helper reports "card removed" whenever bit0 reads 0, which silently drops
     * the access. */
    return s1_pcie_endpoint(s) && s->training_complete && !s->reset_busy;
}

static void s1_pcie_training_done(void *opaque)
{
    S1PcieState *s = opaque;
    s->training_complete = (s->regs[0x47c / 4] & 1) &&
                           s1_pcie_endpoint(s) && !s->reset_busy;
    if (s->training_complete) {
        /* Completion is reported in bit6; bit0 keeps its written value so the
         * stock card-present check keeps answering "present". */
        s->regs[0x47c / 4] |= BIT(6);
    }
}

static void s1_pcie_reset_done(void *opaque)
{
    S1PcieState *s = opaque;
    s->reset_busy = false;
    if (s->regs[0x47c / 4] & 1) {
        timer_mod(s->training_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 10000);
    }
}

static bool s1_pcie_trace_enabled(void)
{
    static int enabled = -1;
    if (enabled < 0) {
        enabled = g_strcmp0(g_getenv("S1_PCIE_TRACE"), "1") == 0;
    }
    return enabled;
}

static uint64_t s1_pcie_elb_read(void *opaque, hwaddr offset, unsigned size)
{
    S1PcieState *s = opaque;
    uint32_t value = s->regs[offset / 4];
    if (offset == 0x464) {
        value = (value & ~BIT(8)) | (s1_pcie_link_up(s) ? BIT(8) : 0);
    } else if (offset == 0x494) {
        value = (value & ~BIT(4)) | (s1_pcie_endpoint(s) ? BIT(4) : 0);
    } else if (offset == 0x500) {
        value = (value & ~0x0f000000u) | (s->reset_busy ? BIT(24) : 0);
    }
    if (s1_pcie_trace_enabled()) {
        /* Opt-in observation only: never changes the returned value. */
        fprintf(stderr, "S1_PCIE_ELB read off=0x%03x value=0x%08x ep=%d "
                "train_bit=%d training_done=%d reset=%d\n", (unsigned)offset,
                value, s1_pcie_endpoint(s) != NULL,
                !!(s->regs[0x47c / 4] & 1), s->training_complete, s->reset_busy);
    }
    return value;
}

static void s1_pcie_elb_write(void *opaque, hwaddr offset, uint64_t value,
                             unsigned size)
{
    S1PcieState *s = opaque;
    if (offset == 0) {
        s->regs[0] &= ~value; /* Original IRQ handler reads then W1C. */
        return;
    }
    s->regs[offset / 4] = value;
    if (s1_pcie_trace_enabled()) {
        /* Opt-in observation only; the stored value is unchanged. */
        fprintf(stderr, "S1_PCIE_ELB write off=0x%03x value=0x%08x ep=%d\n",
                (unsigned)offset, (uint32_t)value, s1_pcie_endpoint(s) != NULL);
    }
    if (offset == 0x47c) {
        s->training_complete = false;
        timer_del(s->training_timer);
        if (value & 1) {
            timer_mod(s->training_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 10000);
        } else {
            PCIDevice *endpoint = s1_pcie_endpoint(s);
            if (endpoint) { device_cold_reset(DEVICE(endpoint)); }
        }
    } else if (offset == 0x500 && (value & BIT(4))) {
        s->reset_busy = true;
        s->training_complete = false;
        timer_del(s->training_timer);
        timer_mod(s->reset_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 10000);
    }
}

/* Platform PCIe aperture, opt in with S1_PCIE_CFG_WINDOW=1.
 *
 * The original device tree puts the outbound CPU windows at 0x400000000
 * (CFG0) and 0x410000000 (CFG1), but the stock driver (dw_pcie_prog_viewport_
 * cfg0 / _cfg1 / _mem_outbound) programs the iATU bases as AXI-relative
 * offsets: viewport 0 flips between CFG0 [0, 0x0fffffff] and MEM
 * [0, 0x1fffffe], viewport 1 is CFG1 [0x10000000, 0x1fffffff]. The upstream
 * model places each viewport region at its raw base, i.e. at CPU address 0,
 * so nothing ever answered the device-tree windows and the stock kernel saw
 * no endpoint.
 *
 * This aperture covers CPU 0x400000000 + 512 MiB and routes each access the
 * way an AXI-relative iATU lookup does: the first enabled outbound viewport
 * whose [base, limit] covers (address - 0x400000000) wins. A memory viewport
 * becomes a PCI bus access at (relative - base) + target, a config viewport
 * a config-space access on the bus/devfn encoded in the target, which the
 * stock driver rewrites before every access. No covering viewport is a
 * decode error, like any unmodelled address.
 *
 * Which viewport wins when two cover the same address is a hardware detail
 * this model guesses (lowest index); it stays off unless asked for. */
#define S1_PCIE_AXI_BASE 0x400000000ULL
#define S1_PCIE_AXI_SIZE 0x20000000ULL
#define S1_PCIE_ATU_ENABLE BIT(31)
#define S1_PCIE_ATU_TYPE_MEM 0
#define S1_PCIE_ATU_BUS(x) (((x) >> 24) & 0xff)
#define S1_PCIE_ATU_DEVFN(x) (((x) >> 16) & 0xff)

static DesignwarePCIEViewport *s1_pcie_axi_viewport(S1PcieState *s,
                                                  hwaddr relative,
                                                  unsigned size)
{
    DesignwarePCIERoot *root = &s->host.root;

    for (unsigned i = 0; i < DESIGNWARE_PCIE_NUM_VIEWPORTS; i++) {
        DesignwarePCIEViewport *viewport =
            &root->viewports[DESIGNWARE_PCIE_VIEWPORT_OUTBOUND][i];
        /* The 32-bit inclusive limit shares the base's upper 32 bits. */
        uint64_t limit = (viewport->base & ~UINT64_C(0xffffffff)) | viewport->limit;

        if (!(viewport->cr[1] & S1_PCIE_ATU_ENABLE) || limit < viewport->base) {
            continue;
        }
        if (relative >= viewport->base && relative <= limit) {
            /* Select by the first byte, but never forward a crossing access. */
            return size - 1 <= limit - relative ? viewport : NULL;
        }
    }
    return NULL;
}

static MemTxResult s1_pcie_window_access(void *opaque, hwaddr offset,
                                        uint64_t *value, unsigned size,
                                        bool is_write, MemTxAttrs attrs)
{
    S1PcieState *s = opaque;
    DesignwarePCIEViewport *viewport = s1_pcie_axi_viewport(s, offset, size);
    hwaddr relative;
    unsigned type;

    if (!viewport) {
        return MEMTX_DECODE_ERROR;
    }
    relative = offset - viewport->base;
    type = viewport->cr[0] & 0x1f;
    if (type == S1_PCIE_ATU_TYPE_MEM) {
        hwaddr pci = relative + viewport->target;
        MemTxResult result;
        uint8_t data[4] = { 0 };

        if (pci < viewport->target || UINT64_MAX - pci < size - 1) {
            return MEMTX_DECODE_ERROR;
        }
        if (is_write) {
            for (unsigned i = 0; i < size; i++) {
                data[i] = *value >> (8 * i);
            }
            result = address_space_write(&s->outbound_memory, pci,
                                         attrs, data, size);
        } else {
            result = address_space_read(&s->outbound_memory, pci,
                                        attrs, data, size);
            *value = 0;
            for (unsigned i = 0; i < size; i++) {
                *value |= (uint64_t)data[i] << (8 * i);
            }
        }
        if (s1_pcie_trace_enabled()) {
            fprintf(stderr, "S1_PCIE_AXI off=0x%09llx size=%u mem pci=0x%llx %s -> 0x%0*llx result=%u\n",
                    (unsigned long long)offset, size, (unsigned long long)pci,
                    is_write ? "write" : "read", size * 2,
                    (unsigned long long)*value, result);
        }
        return result;
    }
    if (type == 4 || type == 5) { /* DesignWare CFG0 / CFG1 TLP types. */
        PCIDevice *device = pci_find_device(pci_get_bus(PCI_DEVICE(&s->host.root)),
                                            S1_PCIE_ATU_BUS(viewport->target),
                                            S1_PCIE_ATU_DEVFN(viewport->target));
        uint32_t address;

        if (!device) {
            if (!is_write) {
                *value = UINT64_MAX;
            }
            return MEMTX_OK;
        }
        address = relative & (pci_config_size(device) - 1);
        if (size > pci_config_size(device) - address) {
            return MEMTX_DECODE_ERROR;
        }
        if (is_write) {
            pci_host_config_write_common(device, address, pci_config_size(device),
                                         *value, size);
        } else {
            *value = pci_host_config_read_common(device, address,
                                                 pci_config_size(device), size);
        }
        if (s1_pcie_trace_enabled()) {
            fprintf(stderr, "S1_PCIE_AXI off=0x%09llx size=%u cfg%u devfn=0x%02x %s -> 0x%0*llx\n",
                    (unsigned long long)offset, size, type - 4, device->devfn,
                    is_write ? "write" : "read", size * 2,
                    (unsigned long long)*value);
        }
        return MEMTX_OK;
    }
    /* I/O, messages and unsupported transaction types are not CFG aliases. */
    return MEMTX_DECODE_ERROR;
}

static MemTxResult s1_pcie_window_read(void *opaque, hwaddr offset,
                                      uint64_t *value, unsigned size,
                                      MemTxAttrs attrs)
{
    return s1_pcie_window_access(opaque, offset, value, size, false, attrs);
}

static MemTxResult s1_pcie_window_write(void *opaque, hwaddr offset,
                                       uint64_t value, unsigned size,
                                       MemTxAttrs attrs)
{
    return s1_pcie_window_access(opaque, offset, &value, size, true, attrs);
}

static const MemoryRegionOps s1_pcie_window_ops = {
    .read_with_attrs = s1_pcie_window_read,
    .write_with_attrs = s1_pcie_window_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 1, .max_access_size = 4 },
};

static const MemoryRegionOps s1_pcie_elb_ops = {
    .read = s1_pcie_elb_read,
    .write = s1_pcie_elb_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 4, .max_access_size = 4, .unaligned = false },
    .impl = { .min_access_size = 4, .max_access_size = 4 },
};

static void s1_pcie_realize(DeviceState *dev, Error **errp)
{
    S1PcieState *s = S1_PCIE(dev);
    SysBusDevice *host = SYS_BUS_DEVICE(&s->host);
    pci_bridge_map_irq(&s->host.root.parent_obj, "dw-pcie", pci_swizzle_map_irq_fn);
    sysbus_realize(host, &error_fatal);
    sysbus_mmio_map(host, 0, 0x7c1c0000);
    /* Original platform IRQ index0 is MSI, index1 is ELB control.
     * A single devfn0 endpoint uses INTxA; multi-slot/hotplug is not modeled. */
    sysbus_connect_irq(host, 3, qdev_get_gpio_in(s->gic, 320));
    sysbus_connect_irq(host, 0, qdev_get_gpio_in(s->gic, 333));
    memory_region_init_io(&s->elb, OBJECT(s), &s1_pcie_elb_ops, s, "s1-pcie.elb", 0x1000);
    sysbus_init_mmio(SYS_BUS_DEVICE(s), &s->elb);
    sysbus_mmio_map(SYS_BUS_DEVICE(s), 0, 0x7c30c000);
    if (g_strcmp0(g_getenv("S1_PCIE_CFG_WINDOW"), "1") == 0) {
        /* These viewports contain AXI-relative offsets on S1. The platform
         * aperture routes them above 4 GiB; retaining upstream's raw CPU
         * aliases would also mask the independent RTOS low RAM. Detached
         * regions still retain their register/update state, but never map. */
        for (unsigned i = 0; i < DESIGNWARE_PCIE_NUM_VIEWPORTS; i++) {
            DesignwarePCIEViewport *viewport =
                &s->host.root.viewports[DESIGNWARE_PCIE_VIEWPORT_OUTBOUND][i];
            memory_region_del_subregion(get_system_memory(), &viewport->mem);
            memory_region_del_subregion(get_system_memory(), &viewport->cfg);
        }
        /* CPU outbound traffic must not use the endpoint DMA address space:
         * its default inbound window falls through to system RAM. */
        address_space_init(&s->outbound_memory, &s->host.pci.memory,
                           "s1-pcie-outbound-memory");
        memory_region_init_io(&s->aperture, OBJECT(s), &s1_pcie_window_ops, s,
                              "s1-pcie.axi-aperture", S1_PCIE_AXI_SIZE);
        memory_region_add_subregion(get_system_memory(), S1_PCIE_AXI_BASE,
                                    &s->aperture);
        fprintf(stderr, "s1-pcie: platform PCIe aperture enabled at 0x400000000 "
                "(hypothesis-driven model)\n");
    }
    s->training_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, s1_pcie_training_done, s);
    s->reset_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, s1_pcie_reset_done, s);
}

static void s1_pcie_init(Object *obj)
{
    S1PcieState *s = S1_PCIE(obj);
    object_initialize_child(obj, "host", &s->host, TYPE_DESIGNWARE_PCIE_HOST);
}

static void s1_pcie_class_init(ObjectClass *oc, void *data)
{
    DEVICE_CLASS(oc)->realize = s1_pcie_realize;
    DEVICE_CLASS(oc)->user_creatable = false;
}

static const TypeInfo s1_pcie_type = {
    .name = TYPE_S1_PCIE,
    .parent = TYPE_SYS_BUS_DEVICE,
    .instance_size = sizeof(S1PcieState),
    .instance_init = s1_pcie_init,
    .class_init = s1_pcie_class_init,
};

static void s1_pcie_register_types(void) { type_register_static(&s1_pcie_type); }
type_init(s1_pcie_register_types)

void s1_pcie_board_init(MachineState *machine, DeviceState *gic)
{
    if (g_strcmp0(g_getenv("S1_PCIE"), "1") != 0) { return; }
    if (!s1_rtos_native_profile(OBJECT(machine))) {
        error_report("S1_PCIE requires native s1-rtos");
        exit(1);
    }
    S1PcieState *s = S1_PCIE(qdev_new(TYPE_S1_PCIE));
    s->gic = gic;
    sysbus_realize_and_unref(SYS_BUS_DEVICE(s), &error_fatal);
}
