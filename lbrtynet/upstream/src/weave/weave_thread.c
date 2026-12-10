/*
 * src/weave/weave_thread.c
 * Thread functions
 */

#include "weave.h"

void *breath_thread(void *arg)
{
    weave_ctx_t *w = (weave_ctx_t *)arg;
    while (w->running) {
        if (w->state == WEAVE_STATE_BREATHING || w->state == WEAVE_STATE_SEGMENTED) {
            weave_breathe(w);
        }
        state_transition(w);
        /* [fix] Upstream wrote weave.status once at startup, so state,
         * peers, uptime and message counters were frozen at their initial
         * values (state could read INIT or BREATHING depending on a thread
         * race). Refresh it every heartbeat so it reflects the live kernel. */
        write_status_file();
        sleep(WEAVE_HEARTBEAT_SEC);
    }
    return NULL;
}

void *bus_thread(void *arg)
{
    weave_ctx_t *w = (weave_ctx_t *)arg;
    char buf[WEAVE_MSG_MAX];
    while (w->running) {
        if (bus_recv(buf, sizeof(buf)) > 0) {
            if (strncmp(buf, "ANNOUNCE:", 9) == 0) {
                char id[64];
                sscanf(buf + 9, "%63s", id);
                LOG_DBG("heard announce from %s", id);
            } else if (strncmp(buf, "EMERGENCY:", 10) == 0) {
                char sender[64], msg[512];
                sscanf(buf + 10, "%63[^:]:%511s", sender, msg);
                emergency_recv(sender, msg);
            }
        }
        usleep(10000);
    }
    return NULL;
}
/* [fix] Upstream defined blade_run_all() but nothing called it, so a
 * loaded blade bound its socket and never serviced it. Each blade run()
 * does one bounded pass (peerd: select() with a 100 ms timeout). */
void *blade_thread(void *arg)
{
    weave_ctx_t *w = (weave_ctx_t *)arg;
    while (w->running) {
        if (w->blades) blade_run_all(w->blades);
        else usleep(100000);
    }
    return NULL;
}
