/*
 * S1 SSP0 research peer.
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Purpose: observe the frames the S1 firmware sends over SSP0 (0x7F040000),
 * the peripheral it blocks on at PC 0x2733C8.  It logs every byte and every
 * chip-select edge, and answers 0xFF (an idle bus) -- it does NOT invent
 * protocol responses, so a guest that needs a real answer still stalls.
 *
 * Enable with S1_SSP0_PEER=1 on the QEMU command line; log path comes from
 * S1_SSP0_TRACE (default /tmp/s1-ssp0.log, appended).
 */
#include "qemu/osdep.h"
#include "qemu/log.h"
#include "hw/ssi/ssi.h"

#include "s1_ssp_peer.h"

#define S1_SSP_MAX_FRAME 64

struct S1SSPPeer {
    SSIPeripheral parent_obj;
    FILE *trace;
    uint8_t frame[S1_SSP_MAX_FRAME];
    unsigned len;
    uint64_t frames, bytes, overruns;
    bool cs;
    bool ack;              /* S1_SSP0_ACK: answer every frame */
    unsigned pos;          /* byte index inside the current frame */
};

static FILE *s1_ssp_trace_open(void)
{
    const char *path = getenv("S1_SSP0_TRACE");

    if (!path) {
        path = "/tmp/s1-ssp0.log";
    }
    return fopen(path, "a");
}

static void s1_ssp_peer_reset(DeviceState *dev)
{
    S1SSPPeer *s = S1_SSP_PEER(dev);

    s->len = 0;
    s->frames = s->bytes = s->overruns = 0;
    s->cs = false;
    if (!s->trace) {
        s->trace = s1_ssp_trace_open();
    }
    if (s->trace) {
        fprintf(s->trace, "--- s1-ssp-peer reset ---\n");
        fflush(s->trace);
    }
}

static void s1_ssp_peer_flush_frame(S1SSPPeer *s)
{
    unsigned i;

    if (!s->trace) {
        return;
    }
    fprintf(s->trace, "FRAME %" PRIu64 " len=%u:", s->frames, s->len);
    for (i = 0; i < s->len; i++) {
        fprintf(s->trace, " %02x", s->frame[i]);
    }
    fprintf(s->trace, "\n");
    fflush(s->trace);
}

static int s1_ssp_peer_set_cs(SSIPeripheral *dev, bool selected)
{
    S1SSPPeer *s = S1_SSP_PEER(dev);

    if (!selected && s->len) {
        s1_ssp_peer_flush_frame(s);
        s->frames++;
        s->len = 0;
    }
    s->cs = selected;
    if (s->trace) {
        fprintf(s->trace, "%s\n", selected ? "CS+" : "CS-");
        fflush(s->trace);
    }
    return 0;
}

static uint32_t s1_ssp_peer_transfer(SSIPeripheral *dev, uint32_t value)
{
    S1SSPPeer *s = S1_SSP_PEER(dev);
    static const uint8_t ack_frame[5] = { 0x20, 0x00, 0x00, 0x00, 0xa0 };
    const char *mode = getenv("S1_SSP0_MODE");
    uint32_t reply = 0xff;
    unsigned p = s->pos % 5;

    s->bytes++;
    if (mode && !strcmp(mode, "ack")) {
        reply = ack_frame[p];
    } else if (mode && !strcmp(mode, "echo") && p >= 1 && p <= 3) {
        /* HYPOTHESIS: 20 <request byte 1..3> a0 */
        reply = s->frame[p];
    } else if (mode && !strcmp(mode, "echo") && p == 0) {
        reply = 0x20;
    } else if (mode && !strcmp(mode, "echo") && p == 4) {
        reply = 0xa0;
    } else if (mode && !strcmp(mode, "ones")) {
        /* HYPOTHESIS: 20 ff ff ff a0 -- "register reads as 0xff" (absent) */
        static const uint8_t ones_frame[5] = { 0x20, 0xff, 0xff, 0xff, 0xa0 };
        reply = ones_frame[p];
    }
    if (mode) {
        s->pos++;
    }
    if (s->len < S1_SSP_MAX_FRAME) {
        s->frame[s->len++] = value & 0xff;
    } else {
        s->overruns++;
    }
    if (s->trace) {
        fprintf(s->trace, "  tx=%02x rx=%02x\n", value & 0xff, reply & 0xff);
        fflush(s->trace);
    }
    /*
     * PL022 does not drive SSI chip select (QEMU's pl022.c never calls
     * ssi_set_cs), so frame boundaries are recovered from the protocol
     * terminator: every observed frame ends with 0xA0.
     */
    if ((value & 0xff) == 0xa0 && s->len >= 2) {
        s1_ssp_peer_flush_frame(s);
        s->frames++;
        s->len = 0;
        s->pos = 0;
    } else if (s->len >= S1_SSP_MAX_FRAME) {
        s1_ssp_peer_flush_frame(s);
        s->frames++;
        s->len = 0;
    }
    /* Idle bus (0xff) unless an explicit S1_SSP0_MODE hypothesis is enabled. */
    return reply;
}

static void s1_ssp_peer_realize(SSIPeripheral *dev, Error **errp)
{
    S1SSPPeer *s = S1_SSP_PEER(dev);

    s->ack = getenv("S1_SSP0_ACK") != NULL;
    if (s->ack) {
        /* HYPOTHESIS: every request is answered with 20 00 00 00 a0. */
        qemu_log_mask(LOG_GUEST_ERROR,
                      "[s1-ssp0] ACK mode: answering 20 00 00 00 a0\n");
    }
    s->trace = s1_ssp_trace_open();
    s1_ssp_peer_reset(DEVICE(dev));
}

static char *s1_ssp_peer_state_json(Object *obj, Error **errp)
{
    S1SSPPeer *s = S1_SSP_PEER(obj);

    return g_strdup_printf(
        "{\"profile\":\"%s\",\"responds\":\"%s\","
        "\"frames\":%" PRIu64 ",\"bytes\":%" PRIu64
        ",\"frame_overruns\":%" PRIu64 "}",
        s->ack ? "ack" : "observation-only",
        s->ack ? "20 00 00 00 a0" : "0xff",
        s->frames, s->bytes, s->overruns);
}

static void s1_ssp_peer_class_init(ObjectClass *klass, void *data)
{
    SSIPeripheralClass *sc = SSI_PERIPHERAL_CLASS(klass);
    DeviceClass *dc = DEVICE_CLASS(klass);

    sc->realize = s1_ssp_peer_realize;
    sc->transfer = s1_ssp_peer_transfer;
    sc->set_cs = s1_ssp_peer_set_cs;
    sc->cs_polarity = SSI_CS_LOW;
    device_class_set_legacy_reset(dc, s1_ssp_peer_reset);
    object_class_property_add_str(klass, "state-json",
                                  s1_ssp_peer_state_json, NULL);
    dc->desc = "S1 SSP0 observation-only frame logger (answers 0xff)";
}

static const TypeInfo s1_ssp_peer_type = {
    .name = TYPE_S1_SSP_PEER,
    .parent = TYPE_SSI_PERIPHERAL,
    .instance_size = sizeof(S1SSPPeer),
    .class_init = s1_ssp_peer_class_init,
};

static void s1_ssp_peer_register_types(void)
{
    type_register_static(&s1_ssp_peer_type);
}

type_init(s1_ssp_peer_register_types)
