/*
 * src/weave/weave_emergency.c
 * Emergency broadcast (noo-ebs)
 */

#include "weave.h"

typedef struct {
    char msg[512];
    char sender[64];
    time_t created;
    int retry_count;
    int delivered;
} emergency_msg_t;

static emergency_msg_t g_emergency_queue[16];
static int g_emergency_count = 0;

void emergency_send(const char *msg)
{
    if (g_ctx.state == WEAVE_STATE_SEGMENTED) {
        LOG_WARN("Cannot send emergency: node is segmented (transport only)");
        return;
    }

    if (g_emergency_count < 16) {
        emergency_msg_t *e = &g_emergency_queue[g_emergency_count++];
        safe_strlcpy(e->msg, msg, sizeof(e->msg));
        safe_strlcpy(e->sender, g_ctx.node_id, sizeof(e->sender));
        e->created = time(NULL);
        e->retry_count = 0;
        e->delivered = 0;
    }
    char buf[WEAVE_MSG_MAX];
    snprintf(buf, sizeof(buf), "EMERGENCY:%s:%s", g_ctx.node_id, msg);
    weave_bus_send("WEAVE:emergency", buf);
    LOG_INFO("EMERGENCY broadcast: %s", msg);
}

void emergency_recv(const char *sender, const char *msg)
{
    if (!is_trusted(sender, TRUST_PEER)) {
        LOG_DBG("Ignoring emergency from untrusted node: %s", sender);
        return;
    }
    printf("\n\033[41m\033[1m🚨 EMERGENCY from %s: %s\033[0m\n", sender, msg);
    LOG_WARN("EMERGENCY received from %s: %s", sender, msg);
    char buf[WEAVE_MSG_MAX];
    snprintf(buf, sizeof(buf), "EMERGENCY:%s:%s", sender, msg);
    weave_bus_send("WEAVE:emergency", buf);
}

void emergency_retry(void)
{
    for (int i = 0; i < g_emergency_count; i++) {
        if (!g_emergency_queue[i].delivered) {
            char buf[WEAVE_MSG_MAX];
            snprintf(buf, sizeof(buf), "EMERGENCY:%s:%s", 
                     g_emergency_queue[i].sender, g_emergency_queue[i].msg);
            weave_bus_send("WEAVE:emergency", buf);
            g_emergency_queue[i].retry_count++;
            if (g_emergency_queue[i].retry_count > 10) {
                LOG_WARN("emergency message expired: %s", g_emergency_queue[i].msg);
                g_emergency_queue[i].delivered = 1;
            }
        }
    }
}