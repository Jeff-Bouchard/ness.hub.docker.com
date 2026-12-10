/*
 * src/blades/peerd/peerd.c
 * LBRTYnet Peer Discovery Blade
 * BSD 2-Clause License
 *
 * Compile: gcc -shared -fPIC -std=gnu99 -Wall -Wextra -O2 \
 *          -o peerd.blade peerd.c -lnanomsg
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <time.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <net/if.h>
#include <ifaddrs.h>

/* ------------------------------------------------------------------ */
/* OS API provided by weave                                            */
/* ------------------------------------------------------------------ */

typedef struct {
    void (*log_info)(const char *fmt, ...);
    void (*log_warn)(const char *fmt, ...);
    void (*log_err)(const char *fmt, ...);
    int (*bus_send)(const char *topic, const char *msg);
    int (*bus_recv)(char *buf, int len);
    const char *(*get_node_id)(void);
    void *node_context;
    int bus_sock;
} blade_os_t;

static blade_os_t *g_os = NULL;

#define LOG_INFO(fmt, ...) do { if (g_os) g_os->log_info(fmt, ##__VA_ARGS__); } while(0)
#define LOG_WARN(fmt, ...) do { if (g_os) g_os->log_warn(fmt, ##__VA_ARGS__); } while(0)
#define LOG_ERR(fmt, ...)  do { if (g_os) g_os->log_err(fmt, ##__VA_ARGS__); } while(0)

/* ------------------------------------------------------------------ */
/* Constants                                                           */
/* ------------------------------------------------------------------ */

#define PEERD_PORT              42424
#define PEERD_BUF_SIZE          512
#define PEERD_MAX_PEERS         64
#define PEERD_PEER_TTL_SEC      3600
#define PEERD_ANNOUNCE_SEC      300
#define PEERD_STUN_INTERVAL_SEC 1800

#define MSG_ANNOUNCE    "LBRTY ANNOUNCE"
#define MSG_DISCOVER    "LBRTY DISCOVER"   /* [fix] per peerd.h protocol */
#define MSG_PEER        "LBRTY PEER"
#define MSG_PEERS       "LBRTY PEERS"
#define MSG_PEERLIST    "LBRTY PEERLIST"

/* ------------------------------------------------------------------ */
/* Peer entry                                                          */
/* ------------------------------------------------------------------ */

typedef struct peer_entry {
    struct sockaddr_in addr;
    char node_id[32];
    char version[16];
    time_t last_seen;
    int active;
} peer_entry_t;

static peer_entry_t g_peers[PEERD_MAX_PEERS];
static int g_npeer = 0;
static int g_sock = -1;
static time_t g_last_announce = 0;
static time_t g_last_stun = 0;
static time_t g_last_expire = 0;
/* [fix] manifest URL advertised to DISCOVER requests. Empty = stay
 * silent: never point a bootstrapping node at a URL nobody serves. */
static char g_manifest_url[256] = "";

/* ------------------------------------------------------------------ */
/* Peer registry                                                        */
/* ------------------------------------------------------------------ */

static void registry_expire(void)
{
    time_t now = time(NULL);
    for (int i = 0; i < g_npeer; i++) {
        if (g_peers[i].active && (now - g_peers[i].last_seen) > PEERD_PEER_TTL_SEC) {
            LOG_INFO("expiring peer %s", inet_ntoa(g_peers[i].addr.sin_addr));
            g_peers[i].active = 0;
        }
    }
}

static peer_entry_t *registry_find(const struct sockaddr_in *addr)
{
    for (int i = 0; i < g_npeer; i++) {
        if (g_peers[i].active && g_peers[i].addr.sin_addr.s_addr == addr->sin_addr.s_addr)
            return &g_peers[i];
    }
    return NULL;
}

static peer_entry_t *registry_find_slot(void)
{
    for (int i = 0; i < g_npeer; i++) {
        if (!g_peers[i].active) return &g_peers[i];
    }
    if (g_npeer < PEERD_MAX_PEERS) return &g_peers[g_npeer++];
    return NULL;
}

static void registry_update(const struct sockaddr_in *addr, const char *node_id, const char *version)
{
    peer_entry_t *p = registry_find(addr);
    if (!p) {
        p = registry_find_slot();
        if (!p) {
            LOG_WARN("peer registry full");
            return;
        }
        LOG_INFO("new peer: %s id=%s", inet_ntoa(addr->sin_addr), node_id);
    }
    memcpy(&p->addr, addr, sizeof(*addr));
    strncpy(p->node_id, node_id, sizeof(p->node_id)-1);
    strncpy(p->version, version, sizeof(p->version)-1);
    p->last_seen = time(NULL);
    p->active = 1;
}

/* ------------------------------------------------------------------ */
/* Message handlers                                                    */
/* ------------------------------------------------------------------ */

static void send_announce(int sock)
{
    char msg[PEERD_BUF_SIZE];
    struct sockaddr_in bcast;
    const char *node_id = g_os ? g_os->get_node_id() : "unknown";

    snprintf(msg, sizeof(msg), "%s %s %s", MSG_ANNOUNCE, "0.7.2", node_id);
    memset(&bcast, 0, sizeof(bcast));
    bcast.sin_family = AF_INET;
    bcast.sin_port = htons(PEERD_PORT);
    bcast.sin_addr.s_addr = htonl(INADDR_BROADCAST);
    sendto(sock, msg, strlen(msg), 0, (struct sockaddr *)&bcast, sizeof(bcast));
}

/* ------------------------------------------------------------------ */
/* STUN stub                                                           */
/* ------------------------------------------------------------------ */

static void stun_refresh(void)
{
    LOG_INFO("STUN: discovery (stub)");
}

/* ------------------------------------------------------------------ */
/* Blade lifecycle                                                     */
/* ------------------------------------------------------------------ */

static int blade_init(void *os_api, void *node, int bus_sock)
{
    int bcast = 1;
    struct sockaddr_in bind_addr;
    (void)node;
    (void)bus_sock;

    g_os = (blade_os_t *)os_api;
    LOG_INFO("peerd.blade initializing");

    g_sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (g_sock < 0) { LOG_ERR("socket failed"); return -1; }
    setsockopt(g_sock, SOL_SOCKET, SO_BROADCAST, &bcast, sizeof(bcast));
    int one = 1;
    setsockopt(g_sock, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));

    memset(&bind_addr, 0, sizeof(bind_addr));
    bind_addr.sin_family = AF_INET;
    bind_addr.sin_addr.s_addr = htonl(INADDR_ANY);
    bind_addr.sin_port = htons(PEERD_PORT);
    if (bind(g_sock, (struct sockaddr *)&bind_addr, sizeof(bind_addr)) < 0) {
        LOG_ERR("bind failed");
        close(g_sock);
        g_sock = -1;
        return -1;
    }
    LOG_INFO("listening on UDP port %d", PEERD_PORT);
    {
        const char *u = getenv("LBRTY_PEER_MANIFEST_URL");
        if (u && *u) {
            strncpy(g_manifest_url, u, sizeof(g_manifest_url) - 1);
            LOG_INFO("DISCOVER replies advertise %s", g_manifest_url);
        } else {
            LOG_INFO("LBRTY_PEER_MANIFEST_URL unset: DISCOVER requests get no reply");
        }
    }
    stun_refresh();
    return 0;
}

static int blade_run(void)
{
    char buf[PEERD_BUF_SIZE];
    struct sockaddr_in from;
    socklen_t from_len;
    fd_set rset;
    struct timeval tv;
    time_t now = time(NULL);

    if (g_sock < 0) return 0;

    if (now - g_last_stun >= PEERD_STUN_INTERVAL_SEC) {
        stun_refresh();
        g_last_stun = now;
    }
    if (now - g_last_announce >= PEERD_ANNOUNCE_SEC) {
        send_announce(g_sock);
        g_last_announce = now;
    }
    if (now - g_last_expire >= 60) {
        registry_expire();
        g_last_expire = now;
    }

    FD_ZERO(&rset);
    FD_SET(g_sock, &rset);
    tv.tv_sec = 0;
    tv.tv_usec = 100000;
    if (select(g_sock + 1, &rset, NULL, NULL, &tv) <= 0) return 0;

    from_len = sizeof(from);
    ssize_t n = recvfrom(g_sock, buf, sizeof(buf)-1, 0, (struct sockaddr *)&from, &from_len);
    if (n <= 0) return 0;
    buf[n] = '\0';

    if (strncmp(buf, MSG_ANNOUNCE, strlen(MSG_ANNOUNCE)) == 0) {
        char version[16], node_id[32];
        sscanf(buf + strlen(MSG_ANNOUNCE), " %15s %31s", version, node_id);
        registry_update(&from, node_id, version);
    } else if (strncmp(buf, MSG_PEERLIST, strlen(MSG_PEERLIST)) == 0) {
        /* a reply, not a request: ignore */
    } else if (strncmp(buf, MSG_PEERS, strlen(MSG_PEERS)) == 0) {
        char out[PEERD_BUF_SIZE];
        size_t off = (size_t)snprintf(out, sizeof(out), "%s", MSG_PEERLIST);
        for (int i = 0; i < g_npeer; i++) {
            if (!g_peers[i].active) continue;
            char ent[32];
            int k = snprintf(ent, sizeof(ent), " %s:%u",
                             inet_ntoa(g_peers[i].addr.sin_addr),
                             (unsigned)ntohs(g_peers[i].addr.sin_port));
            if (k <= 0 || off + (size_t)k >= sizeof(out)) break;
            memcpy(out + off, ent, (size_t)k + 1);
            off += (size_t)k;
        }
        sendto(g_sock, out, off, 0, (struct sockaddr *)&from, from_len);
    } else if (strncmp(buf, MSG_DISCOVER, strlen(MSG_DISCOVER)) == 0) {
        if (g_manifest_url[0]) {
            char out[PEERD_BUF_SIZE];
            int k = snprintf(out, sizeof(out), "%s %s", MSG_PEER, g_manifest_url);
            if (k > 0) sendto(g_sock, out, (size_t)k, 0, (struct sockaddr *)&from, from_len);
        }
    }
    return 0;
}

static int blade_stop(void)
{
    LOG_INFO("peerd.blade stopping");
    if (g_sock >= 0) {
        close(g_sock);
        g_sock = -1;
    }
    return 0;
}

/* ------------------------------------------------------------------ */
/* Exported blade info                                                 */
/* ------------------------------------------------------------------ */

typedef struct {
    uint32_t abi_version;
    int category;
    char name[64];
    char description[128];
    char version[16];
    int (*init)(void *, void *, int);
    int (*run)(void);
    int (*stop)(void);
    int (*morph)(const char *);
} blade_info_t;

/* Exported as the struct itself: weave dlsym()s "blade_info" and reads it
 * as blade_info_t (weave_blade.c). Exporting a pointer made weave read the
 * pointer bytes as the struct, so init was garbage and the blade never loaded. */
blade_info_t blade_info = {
    .abi_version = 1,
    .category = 3,          /* WEAVE_BLADE_NET */
    .name = "peerd",
    .description = "Peer discovery, STUN, and hole punching",
    .version = "0.7.2",
    .init = blade_init,
    .run = blade_run,
    .stop = blade_stop,
    .morph = NULL
};