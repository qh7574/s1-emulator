/* Native S1 memory identity, separate from opt-in external bench fixtures. */
#ifndef HW_ARM_S1_RTOS_PROFILE_H
#define HW_ARM_S1_RTOS_PROFILE_H

#include "hw/boards.h"

#define TYPE_S1_RTOS_MACHINE MACHINE_TYPE_NAME("s1-rtos")

static inline bool s1_rtos_native_profile(Object *obj)
{
    return object_dynamic_cast(obj, TYPE_S1_RTOS_MACHINE) != NULL;
}

static inline bool s1_rtos_split_high_ram(Object *obj)
{
    return s1_rtos_native_profile(obj) ||
           g_strcmp0(g_getenv("S1_SPLIT_HIGH_RAM"), "1") == 0;
}

static inline bool s1_rtos_linux_highmem(Object *obj)
{
    return s1_rtos_native_profile(obj) ||
           g_strcmp0(g_getenv("S1_LINUX_HIGHMEM"), "1") == 0;
}

#endif
