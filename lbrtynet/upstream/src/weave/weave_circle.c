/*
 * src/weave/weave_circle.c
 * Circle Framework state machine
 */

#include "weave.h"

void state_transition(weave_ctx_t *w)
{
    switch (w->state) {
        case WEAVE_STATE_INIT:
            LOG_INFO("Circle: See — observing the wound");
            weave_bus_send("WEAVE:circle", "see");
            w->state = WEAVE_STATE_BREATHING;
            break;
        case WEAVE_STATE_BREATHING:
            break;
        case WEAVE_STATE_MORPHING:
            LOG_INFO("Circle: Morph — transforming");
            weave_bus_send("WEAVE:circle", "morph");
            w->state = WEAVE_STATE_INTEGRATING;
            break;
        case WEAVE_STATE_INTEGRATING:
            LOG_INFO("Circle: Integrate — connecting threads");
            weave_bus_send("WEAVE:circle", "integrate");
            w->state = WEAVE_STATE_BREATHING;
            break;
        case WEAVE_STATE_PEERING:
            LOG_INFO("Circle: Peer — finding others");
            weave_bus_send("WEAVE:circle", "peer");
            w->state = WEAVE_STATE_BREATHING;
            break;
        case WEAVE_STATE_BEAR:
            LOG_INFO("Circle: Bear — witnessing loss");
            weave_bus_send("WEAVE:circle", "bear");
            w->state = WEAVE_STATE_CHOOSING;
            break;
        case WEAVE_STATE_CHOOSING:
            LOG_INFO("Circle: Choose — selecting path");
            weave_bus_send("WEAVE:circle", "choose");
            w->state = WEAVE_STATE_BUILDING;
            break;
        case WEAVE_STATE_BUILDING:
            LOG_INFO("Circle: Build — creating new");
            weave_bus_send("WEAVE:circle", "build");
            w->state = WEAVE_STATE_BREATHING;
            break;
        case WEAVE_STATE_SEGMENTED:
            break;
        default:
            break;
    }
}

void weave_breathe(weave_ctx_t *w)
{
    static time_t last_announce = 0, last_expire = 0, last_safety_check = 0;
    time_t now = time(NULL);

    if (now - last_safety_check >= 30) {
        if (detect_attack() && w->state != WEAVE_STATE_SEGMENTED) {
            segment_network();
        }
        last_safety_check = now;
    }

    if (w->state == WEAVE_STATE_SEGMENTED) {
        try_reintegrate();
    }

    if (now - last_announce >= WEAVE_ANNOUNCE_SEC) {
        char msg[WEAVE_MSG_MAX];
        snprintf(msg, sizeof(msg), "ANNOUNCE:%s", w->node_id);
        weave_bus_send("WEAVE:announce", msg);
        last_announce = now;
    }

    if (now - last_expire >= 60) {
        peer_expire(&w->peers);
        last_expire = now;
    }

    emergency_retry();
    blade_run_all(w->blades);
}