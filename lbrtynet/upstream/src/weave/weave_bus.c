/*
 * src/weave/weave_bus.c
 * nanomsg BUS communication
 */

#include "weave.h"

int bus_init(void)
{
#ifdef HAVE_NANOMSG
    g_ctx.bus_sock = nn_socket(AF_SP, NN_BUS);
    if (g_ctx.bus_sock < 0) {
        LOG_ERR("nn_socket failed: %s", nn_strerror(nn_errno()));
        return -1;
    }
    int timeout = WEAVE_BUS_RECV_TIMEOUT_MS;
    nn_setsockopt(g_ctx.bus_sock, SOL_SOCKET, NN_RCVTIMEO, &timeout, sizeof(timeout));
    nn_bind(g_ctx.bus_sock, WEAVE_BUS_URL);
    nn_connect(g_ctx.bus_sock, WEAVE_BUS_URL);
    LOG_INFO("BUS connected to %s", WEAVE_BUS_URL);
    return 0;
#else
    g_ctx.bus_sock = -1;
    return 0;
#endif
}

void bus_close(void)
{
#ifdef HAVE_NANOMSG
    if (g_ctx.bus_sock >= 0) {
        nn_close(g_ctx.bus_sock);
        g_ctx.bus_sock = -1;
    }
#endif
}

int weave_bus_send(const char *topic, const char *msg)
{
#ifdef HAVE_NANOMSG
    char buf[WEAVE_MSG_MAX];
    if (g_ctx.bus_sock < 0) return -1;
    int n = snprintf(buf, sizeof(buf), "%s %s", topic, msg ? msg : "");
    if (n > 0 && n < (int)sizeof(buf)) {
        pthread_mutex_lock(&g_ctx.bus_mutex);
        nn_send(g_ctx.bus_sock, buf, n, 0);
        pthread_mutex_unlock(&g_ctx.bus_mutex);
        g_ctx.msgs_sent++;
        return 0;
    }
#endif
    return -1;
}

int bus_recv(char *buf, int len)
{
#ifdef HAVE_NANOMSG
    int rc;
    if (g_ctx.bus_sock < 0) return 0;
    pthread_mutex_lock(&g_ctx.bus_mutex);
    rc = nn_recv(g_ctx.bus_sock, buf, len - 1, NN_DONTWAIT);
    pthread_mutex_unlock(&g_ctx.bus_mutex);
    if (rc > 0) {
        buf[rc] = '\0';
        g_ctx.msgs_recv++;
        return rc;
    }
#endif
    return 0;
}