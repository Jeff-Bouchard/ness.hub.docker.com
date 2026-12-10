/*
 * src/weave/weave.c
 * LBRTYnet Weave — Mesh Kernel with Safety Protocol
 * BSD 2-Clause License
 *
 * Version: 0.7.2
 *
 * Weave is the network stack (Layers 1-4). It handles:
 *   - Peer discovery (via peerd blade)
 *   - Mesh routing (iproute2)
 *   - Emergency broadcast (noo-ebs)
 *   - Circle Framework state machine
 *   - Safety protocol (poison pill, network self-defense)
 *   - Blade loading
 *   - Terminal UI (mesh operations only)
 *
 * Compile: gcc -std=gnu99 -Wall -Wextra -O2 -DHAVE_NANOMSG \
 *          -o weave weave.c -ldl -lpthread -lnanomsg -lm
 */

#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <pthread.h>
#include <dlfcn.h>
#include <time.h>
#include <stdarg.h>
#include <math.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/socket.h>
#include <sys/select.h>
#include <sys/wait.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <netdb.h>
#include <dirent.h>
#include <ifaddrs.h>
#include <net/if.h>

#ifdef HAVE_NANOMSG
#include <nanomsg/nn.h>
#include <nanomsg/bus.h>
#endif

/* ------------------------------------------------------------------ */
/* Version and Paths                                                   */
/* ------------------------------------------------------------------ */

#define WEAVE_VERSION       "0.7.2"
#define WEAVE_NAME          "weave"

/* Standard paths */
#define LBRTY_ROOT          "/opt/lbrty"
#define LBRTY_BLADES        "/opt/lbrty/blades"
#define LBRTY_RUN           "/run/lbrty"
#define LBRTY_LOG           "/var/log/lbrty"
#define LBRTY_VAR           "/var/lib/lbrty"
#define LBRTY_TRUST         LBRTY_VAR "/trust.list"

/* Weave-specific paths */
#define WEAVE_PID_FILE      LBRTY_RUN "/weave.pid"
#define WEAVE_STATUS_FILE   LBRTY_RUN "/weave.status"
#define WEAVE_LOG_FILE      LBRTY_LOG "/weave.log"

/* BUS */
#define WEAVE_BUS_URL       "ipc:///tmp/lbrtynet.ipc"
#define WEAVE_BUS_RECV_TIMEOUT_MS 1000

/* Defaults */
#define WEAVE_HEARTBEAT_SEC     10
#define WEAVE_ANNOUNCE_SEC      300
#define WEAVE_WATCHDOG_SEC      30
#define WEAVE_PEER_EXPIRE_SEC   3600

/* Safety Protocol thresholds */
#define SAFETY_MAX_PEER_INFLUX      50
#define SAFETY_MAX_DUPLICATE_ID     3
#define SAFETY_SEGMENT_DURATION     300
#define SAFETY_TRUST_DAYS           30

/* Limits */
#define WEAVE_MAX_BLADES        32
#define WEAVE_MSG_MAX           1024
#define WEAVE_NODE_ID_LEN       64
#define WEAVE_MAX_PEERS         128

/* ------------------------------------------------------------------ */
/* Colors                                                              */
/* ------------------------------------------------------------------ */

#define COLOR_RESET     "\033[0m"
#define COLOR_RED       "\033[31m"
#define COLOR_GREEN     "\033[32m"
#define COLOR_YELLOW    "\033[33m"
#define COLOR_BLUE      "\033[34m"
#define COLOR_MAGENTA   "\033[35m"
#define COLOR_CYAN      "\033[36m"
#define COLOR_WHITE     "\033[37m"
#define COLOR_BOLD      "\033[1m"

/* ------------------------------------------------------------------ */
/* Circle Framework State Machine                                      */
/* ------------------------------------------------------------------ */

typedef enum {
    WEAVE_STATE_INIT,
    WEAVE_STATE_BREATHING,
    WEAVE_STATE_MORPHING,
    WEAVE_STATE_INTEGRATING,
    WEAVE_STATE_PEERING,
    WEAVE_STATE_BEAR,
    WEAVE_STATE_CHOOSING,
    WEAVE_STATE_BUILDING,
    WEAVE_STATE_SEGMENTED,
    WEAVE_STATE_STOPPING
} weave_state_t;

static const char *state_names[] = {
    "INIT", "BREATHING", "MORPHING", "INTEGRATING",
    "PEERING", "BEAR", "CHOOSING", "BUILDING", "SEGMENTED", "STOPPING"
};

/* ------------------------------------------------------------------ */
/* Trust Level                                                         */
/* ------------------------------------------------------------------ */

typedef enum {
    TRUST_UNTRUSTED = 0,
    TRUST_PEER = 1,
    TRUST_VOUCHED = 2,
    TRUST_MANUAL = 3
} trust_level_t;

/* ------------------------------------------------------------------ */
/* Data Structures                                                      */
/* ------------------------------------------------------------------ */

typedef struct trust_entry {
    char            node_id[WEAVE_NODE_ID_LEN];
    trust_level_t   level;
    time_t          trusted_since;
    char            vouched_by[WEAVE_NODE_ID_LEN];
    struct trust_entry *next;
} trust_entry_t;

typedef struct peer {
    char            id[WEAVE_NODE_ID_LEN];
    char            addr[64];
    uint16_t        port;
    char            ext_ip[64];
    uint16_t        ext_port;
    time_t          last_seen;
    time_t          first_seen;
    int             active;
    int             punched;
    int             lbrtynet_segment;
    int             suspicious_count;
    struct peer    *next;
} peer_t;

typedef struct influx_record {
    time_t          timestamp;
    char            node_id[WEAVE_NODE_ID_LEN];
    char            addr[64];
} influx_record_t;

typedef struct blade {
    char            name[64];
    char            path[256];
    void           *handle;
    int            (*init)(void *, void *, int);
    int            (*run)(void);
    int            (*stop)(void);
    struct blade   *next;
} blade_t;

typedef struct command {
    const char     *name;
    int            (*handler)(void *ctx, int argc, char **argv);
    const char     *help;
    struct command *next;
} command_t;

typedef struct weave_ctx {
    volatile int    running;
    volatile weave_state_t state;
    time_t          segmented_until;
    int             verbose;
    int             daemon_mode;
    int             interactive;
    char            node_id[WEAVE_NODE_ID_LEN];
    peer_t         *peers;
    trust_entry_t  *trust_list;
    blade_t        *blades;
    command_t      *commands;
    int             bus_sock;
    pthread_mutex_t bus_mutex;
    pthread_t       breath_thread;
    pthread_t       watchdog_thread;
    pthread_t       bus_thread;
    time_t          start_time;
    uint64_t        msgs_sent;
    uint64_t        msgs_recv;
    char            wound[256];
    char            teacher[256];
    influx_record_t peer_influx[WEAVE_MAX_PEERS];
    int             influx_count;
    time_t          last_influx_reset;
    int             attack_detected;
} weave_ctx_t;

static weave_ctx_t g_ctx;
static pthread_mutex_t g_log_mutex = PTHREAD_MUTEX_INITIALIZER;

/* ------------------------------------------------------------------ */
/* Function Prototypes                                                  */
/* ------------------------------------------------------------------ */

static void log_msg(const char *level, const char *fmt, ...);
static size_t safe_strlcpy(char *dst, const char *src, size_t size);
static int ensure_dir(const char *path, mode_t mode);
static void generate_node_id(char *out, size_t len);
static int load_trust_list(void);
static int save_trust_list(void);
static int is_trusted(const char *node_id, trust_level_t min_level);
static void add_trust(const char *node_id, trust_level_t level, const char *vouched_by);
static void reset_influx_tracking(void);
static int count_recent_peers(int seconds);
static int has_duplicate_node_ids(void);
static int detect_attack(void);
static void segment_network(void);
static void try_reintegrate(void);
static int bus_init(void);
static void bus_close(void);
static int weave_bus_send(const char *topic, const char *msg);
static int bus_recv(char *buf, int len);
static int peers_count(void);
static peer_t *peer_find(peer_t *head, const char *addr, uint16_t port);
static peer_t *peer_add(peer_t **head, const char *id, const char *addr, uint16_t port);
static void peer_expire(peer_t **head);
static void peer_cleanup(peer_t **head);
static int route_add(const char *dest, const char *gateway, const char *iface);
static int route_del(const char *dest);
static void route_show(void);
static void emergency_send(const char *msg);
static void emergency_recv(const char *sender, const char *msg);
static void emergency_retry(void);
static int blade_load(blade_t **head, const char *path);
static int load_blades(blade_t **head, const char *dir);
static void blade_run_all(blade_t *head);
static void blade_stop_all(blade_t **head);
static void state_transition(weave_ctx_t *w);
static void weave_breathe(weave_ctx_t *w);
static void *breath_thread(void *arg);
static void *bus_thread(void *arg);
static int cmd_peers(void *ctx, int argc, char **argv);
static int cmd_routes(void *ctx, int argc, char **argv);
static int cmd_emergency(void *ctx, int argc, char **argv);
static int cmd_status(void *ctx, int argc, char **argv);
static int cmd_circle(void *ctx, int argc, char **argv);
static int cmd_morph(void *ctx, int argc, char **argv);
static int cmd_bear(void *ctx, int argc, char **argv);
static int cmd_choose(void *ctx, int argc, char **argv);
static int cmd_build(void *ctx, int argc, char **argv);
static int cmd_trust(void *ctx, int argc, char **argv);
static int cmd_blade(void *ctx, int argc, char **argv);
static int cmd_quit(void *ctx, int argc, char **argv);
static void register_commands(command_t **head);
static void cleanup_commands(command_t **head);
static void terminal_ui(weave_ctx_t *w);
static void daemonize(void);
static void write_pid_file(void);
static void remove_pid_file(void);
static void write_status_file(void);
static void signal_handler(int sig);
static void setup_signals(void);
static void print_help(const char *progname);

/* ------------------------------------------------------------------ */
/* Logging                                                              */
/* ------------------------------------------------------------------ */

static void log_msg(const char *level, const char *fmt, ...)
{
    va_list args;
    time_t now;
    char timestamp[32];
    struct tm *tm_info;
    FILE *fp = NULL;

    time(&now);
    tm_info = localtime(&now);
    strftime(timestamp, sizeof(timestamp), "%Y-%m-%d %H:%M:%S", tm_info);

    if (!g_ctx.daemon_mode || g_ctx.verbose) {
        fprintf(stderr, "[%s] %s ", timestamp, level);
        va_start(args, fmt);
        vfprintf(stderr, fmt, args);
        va_end(args);
        fprintf(stderr, "\n");
        fflush(stderr);
    }

    if (g_ctx.daemon_mode) {
        pthread_mutex_lock(&g_log_mutex);
        fp = fopen(WEAVE_LOG_FILE, "a");
        if (fp) {
            fprintf(fp, "[%s] %s ", timestamp, level);
            va_start(args, fmt);
            vfprintf(fp, fmt, args);
            va_end(args);
            fprintf(fp, "\n");
            fclose(fp);
        }
        pthread_mutex_unlock(&g_log_mutex);
    }
}

#define LOG_INFO(fmt, ...)  log_msg("INFO", fmt, ##__VA_ARGS__)
#define LOG_WARN(fmt, ...)  log_msg("WARN", fmt, ##__VA_ARGS__)
#define LOG_ERR(fmt, ...)   log_msg("ERROR", fmt, ##__VA_ARGS__)
#define LOG_DBG(fmt, ...)   do { if (g_ctx.verbose) log_msg("DEBUG", fmt, ##__VA_ARGS__); } while(0)

/* ------------------------------------------------------------------ */
/* Utilities                                                            */
/* ------------------------------------------------------------------ */

static size_t safe_strlcpy(char *dst, const char *src, size_t size)
{
    size_t i;
    if (!size) return 0;
    for (i = 0; i < size - 1 && src[i]; i++)
        dst[i] = src[i];
    dst[i] = '\0';
    return i;
}

static int ensure_dir(const char *path, mode_t mode)
{
    struct stat st;
    if (stat(path, &st) == 0) {
        if (S_ISDIR(st.st_mode)) return 0;
        return -1;
    }
    return mkdir(path, mode);
}

static void generate_node_id(char *out, size_t len)
{
    struct ifaddrs *ifa, *p;
    FILE *fp;
    char mac[32];

    if (getifaddrs(&ifa) == 0) {
        for (p = ifa; p; p = p->ifa_next) {
            if (!p->ifa_name) continue;
            if (strcmp(p->ifa_name, "lo") == 0) continue;
            char path[128];
            snprintf(path, sizeof(path), "/sys/class/net/%s/address", p->ifa_name);
            fp = fopen(path, "r");
            if (fp) {
                if (fgets(mac, sizeof(mac), fp)) {
                    char *src = mac, *dst = out;
                    while (*src && (size_t)(dst - out) < len - 1) {
                        if (*src != ':' && *src != '\n') *dst++ = *src;
                        src++;
                    }
                    *dst = '\0';
                    fclose(fp);
                    freeifaddrs(ifa);
                    return;
                }
                fclose(fp);
            }
        }
        freeifaddrs(ifa);
    }
    snprintf(out, len, "weave-%d", (int)getpid());
}

/* ------------------------------------------------------------------ */
/* Trust Management                                                     */
/* ------------------------------------------------------------------ */

static int load_trust_list(void)
{
    FILE *fp = fopen(LBRTY_TRUST, "r");
    char line[256];
    trust_entry_t *t;

    if (!fp) return 0;

    while (fgets(line, sizeof(line), fp)) {
        char node_id[64];
        int level;
        time_t since;
        char vouched[64];

        if (line[0] == '#') continue;
        if (sscanf(line, "%63s %d %ld %63s", node_id, &level, &since, vouched) >= 3) {
            t = calloc(1, sizeof(trust_entry_t));
            if (t) {
                safe_strlcpy(t->node_id, node_id, sizeof(t->node_id));
                t->level = (trust_level_t)level;
                t->trusted_since = since;
                if (vouched[0]) safe_strlcpy(t->vouched_by, vouched, sizeof(t->vouched_by));
                t->next = g_ctx.trust_list;
                g_ctx.trust_list = t;
            }
        }
    }
    fclose(fp);
    return 0;
}

static int save_trust_list(void)
{
    FILE *fp = fopen(LBRTY_TRUST, "w");
    trust_entry_t *t;
    if (!fp) return -1;
    fprintf(fp, "# LBRTYnet Trust List\n");
    fprintf(fp, "# node_id level trusted_since vouched_by\n");
    fprintf(fp, "# level: 0=untrusted, 1=peer, 2=vouched, 3=manual\n");
    for (t = g_ctx.trust_list; t; t = t->next) {
        fprintf(fp, "%s %d %ld %s\n", t->node_id, t->level, (long)t->trusted_since,
                t->vouched_by[0] ? t->vouched_by : "none");
    }
    fclose(fp);
    return 0;
}

static int is_trusted(const char *node_id, trust_level_t min_level)
{
    trust_entry_t *t;
    for (t = g_ctx.trust_list; t; t = t->next) {
        if (strcmp(t->node_id, node_id) == 0) {
            return t->level >= min_level;
        }
    }
    return 0;
}

static void add_trust(const char *node_id, trust_level_t level, const char *vouched_by)
{
    trust_entry_t *t;
    for (t = g_ctx.trust_list; t; t = t->next) {
        if (strcmp(t->node_id, node_id) == 0) {
            t->level = level;
            if (vouched_by) safe_strlcpy(t->vouched_by, vouched_by, sizeof(t->vouched_by));
            return;
        }
    }
    t = calloc(1, sizeof(trust_entry_t));
    if (t) {
        safe_strlcpy(t->node_id, node_id, sizeof(t->node_id));
        t->level = level;
        t->trusted_since = time(NULL);
        if (vouched_by) safe_strlcpy(t->vouched_by, vouched_by, sizeof(t->vouched_by));
        t->next = g_ctx.trust_list;
        g_ctx.trust_list = t;
        save_trust_list();
    }
}

/* ------------------------------------------------------------------ */
/* Safety Protocol — Attack Detection                                  */
/* ------------------------------------------------------------------ */

static void reset_influx_tracking(void)
{
    memset(g_ctx.peer_influx, 0, sizeof(g_ctx.peer_influx));
    g_ctx.influx_count = 0;
    g_ctx.last_influx_reset = time(NULL);
}

static int count_recent_peers(int seconds)
{
    time_t cutoff = time(NULL) - seconds;
    int count = 0;
    peer_t *p = g_ctx.peers;
    while (p) {
        if (p->active && p->first_seen >= cutoff) count++;
        p = p->next;
    }
    return count;
}

static int has_duplicate_node_ids(void)
{
    peer_t *p1, *p2;
    for (p1 = g_ctx.peers; p1; p1 = p1->next) {
        if (!p1->active) continue;
        for (p2 = p1->next; p2; p2 = p2->next) {
            if (!p2->active) continue;
            if (strcmp(p1->id, p2->id) == 0) {
                LOG_WARN("duplicate node ID %s from %s and %s", p1->id, p1->addr, p2->addr);
                return 1;
            }
        }
    }
    return 0;
}

static int detect_attack(void)
{
    time_t now = time(NULL);
    if (now - g_ctx.last_influx_reset > 60) {
        reset_influx_tracking();
    }

    int recent_peers = count_recent_peers(60);
    if (recent_peers > SAFETY_MAX_PEER_INFLUX) {
        LOG_WARN("SAFETY: peer influx detected (%d in 60s)", recent_peers);
        return 1;
    }

    if (has_duplicate_node_ids()) {
        LOG_WARN("SAFETY: duplicate node IDs detected (possible Sybil attack)");
        return 1;
    }

    return 0;
}

/* ------------------------------------------------------------------ */
/* Safety Protocol — Segmentation                                       */
/* ------------------------------------------------------------------ */

static void segment_network(void)
{
    peer_t *p = g_ctx.peers;
    int dropped = 0, kept = 0;

    LOG_WARN("SAFETY: activating poison pill — segmenting network");

    for (p = g_ctx.peers; p; p = p->next) {
        if (is_trusted(p->id, TRUST_VOUCHED)) {
            p->lbrtynet_segment = 1;
            kept++;
        } else {
            p->lbrtynet_segment = 0;
            p->suspicious_count++;
            dropped++;
            LOG_INFO("peer %s dropped from LBRTYnet segment (transport only)", p->id);
        }
    }

    g_ctx.state = WEAVE_STATE_SEGMENTED;
    g_ctx.segmented_until = time(NULL) + SAFETY_SEGMENT_DURATION;
    g_ctx.attack_detected = 1;

    weave_bus_send("WEAVE:segment", "active");
    LOG_WARN("SAFETY: segmented — %d peers kept, %d dropped to transport only", kept, dropped);
}

static void try_reintegrate(void)
{
    if (g_ctx.state != WEAVE_STATE_SEGMENTED) return;
    if (time(NULL) < g_ctx.segmented_until) return;

    LOG_INFO("SAFETY: attempting reintegration");

    peer_t *p = g_ctx.peers;
    int reintegrated = 0;

    for (p = g_ctx.peers; p; p = p->next) {
        if (!p->lbrtynet_segment && is_trusted(p->id, TRUST_VOUCHED)) {
            p->lbrtynet_segment = 1;
            reintegrated++;
        }
    }

    if (reintegrated > 0) {
        LOG_INFO("SAFETY: reintegrated %d peers", reintegrated);
    }

    if (!detect_attack()) {
        g_ctx.state = WEAVE_STATE_CHOOSING;
        g_ctx.attack_detected = 0;
        weave_bus_send("WEAVE:segment", "inactive");
        LOG_INFO("SAFETY: segmentation ended, returning to normal operation");
    }
}

/* ------------------------------------------------------------------ */
/* BUS Communication                                                    */
/* ------------------------------------------------------------------ */

static int bus_init(void)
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

static void bus_close(void)
{
#ifdef HAVE_NANOMSG
    if (g_ctx.bus_sock >= 0) {
        nn_close(g_ctx.bus_sock);
        g_ctx.bus_sock = -1;
    }
#endif
}

static int weave_bus_send(const char *topic, const char *msg)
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

static int bus_recv(char *buf, int len)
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

/* ------------------------------------------------------------------ */
/* Peer Management                                                      */
/* ------------------------------------------------------------------ */

static int peers_count(void)
{
    int count = 0;
    peer_t *p = g_ctx.peers;
    while (p) {
        if (p->active) count++;
        p = p->next;
    }
    return count;
}

static peer_t *peer_find(peer_t *head, const char *addr, uint16_t port)
{
    peer_t *p = head;
    while (p) {
        if (p->active && strcmp(p->addr, addr) == 0 && p->port == port)
            return p;
        p = p->next;
    }
    return NULL;
}

static peer_t *peer_add(peer_t **head, const char *id, const char *addr, uint16_t port)
{
    peer_t *existing = peer_find(*head, addr, port);
    time_t now = time(NULL);

    if (existing) {
        existing->last_seen = now;
        existing->active = 1;
        return existing;
    }

    peer_t *new = calloc(1, sizeof(peer_t));
    if (!new) return NULL;
    safe_strlcpy(new->id, id, sizeof(new->id));
    safe_strlcpy(new->addr, addr, sizeof(new->addr));
    new->port = port;
    new->last_seen = now;
    new->first_seen = now;
    new->active = 1;
    new->lbrtynet_segment = 1;
    new->next = *head;
    *head = new;

    LOG_INFO("new peer: %s@%s:%u", id, addr, port);
    return new;
}

static void peer_expire(peer_t **head)
{
    peer_t *p = *head;
    time_t now = time(NULL);
    while (p) {
        peer_t *next = p->next;
        if (p->active && (now - p->last_seen) > WEAVE_PEER_EXPIRE_SEC) {
            LOG_INFO("peer expired: %s@%s:%u", p->id, p->addr, p->port);
            p->active = 0;
        }
        p = next;
    }
}

static void peer_cleanup(peer_t **head)
{
    peer_t *p = *head, *next;
    while (p) {
        next = p->next;
        free(p);
        p = next;
    }
    *head = NULL;
}

/* ------------------------------------------------------------------ */
/* Mesh Routing                                                         */
/* ------------------------------------------------------------------ */

static int route_add(const char *dest, const char *gateway, const char *iface)
{
    char cmd[256];
    snprintf(cmd, sizeof(cmd), "ip route add %s via %s dev %s 2>/dev/null", dest, gateway, iface);
    int rc = system(cmd);
    if (rc == 0) LOG_INFO("route added: %s via %s dev %s", dest, gateway, iface);
    else LOG_WARN("route add failed: %s", dest);
    return rc;
}

static int route_del(const char *dest)
{
    char cmd[256];
    snprintf(cmd, sizeof(cmd), "ip route del %s 2>/dev/null", dest);
    return system(cmd);
}

static void route_show(void)
{
    char buf[1024];
    FILE *fp = popen("ip route show | grep -E '^[0-9]' 2>/dev/null", "r");
    if (!fp) return;
    printf("\n%sMesh Routes:%s\n", COLOR_BOLD, COLOR_RESET);
    printf("──────────────────────────────────────\n");
    while (fgets(buf, sizeof(buf), fp)) {
        printf("  %s", buf);
    }
    pclose(fp);
}

/* ------------------------------------------------------------------ */
/* Emergency Broadcast                                                  */
/* ------------------------------------------------------------------ */

typedef struct {
    char msg[512];
    char sender[64];
    time_t created;
    int retry_count;
    int delivered;
} emergency_msg_t;

static emergency_msg_t g_emergency_queue[16];
static int g_emergency_count = 0;

static void emergency_send(const char *msg)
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

static void emergency_recv(const char *sender, const char *msg)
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

static void emergency_retry(void)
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

/* ------------------------------------------------------------------ */
/* Blade Loading                                                        */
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

static int blade_load(blade_t **head, const char *path)
{
    blade_t *b = calloc(1, sizeof(blade_t));
    if (!b) return -1;
    safe_strlcpy(b->path, path, sizeof(b->path));
    const char *basename = strrchr(path, '/');
    basename = basename ? basename + 1 : path;
    safe_strlcpy(b->name, basename, sizeof(b->name));
    char *dot = strrchr(b->name, '.');
    if (dot) *dot = '\0';

    b->handle = dlopen(path, RTLD_NOW);
    if (!b->handle) {
        LOG_ERR("dlopen %s failed: %s", path, dlerror());
        free(b);
        return -1;
    }

    struct { int (*init)(void *, void *, int); int (*run)(void); int (*stop)(void); } *info;
    info = dlsym(b->handle, "blade_info");
    if (!info) {
        LOG_ERR("blade %s missing blade_info", b->name);
        dlclose(b->handle);
        free(b);
        return -1;
    }

    b->init = info->init;
    b->run = info->run;
    b->stop = info->stop;

    static blade_os_t blade_os = {
        .log_info = (void*)LOG_INFO,
        .log_warn = (void*)LOG_WARN,
        .log_err = (void*)LOG_ERR,
        .bus_send = weave_bus_send,
        .bus_recv = bus_recv,
        .get_node_id = (void*)g_ctx.node_id,
        .node_context = &g_ctx,
        .bus_sock = g_ctx.bus_sock
    };

    if (b->init) {
        if (b->init(&blade_os, &g_ctx, g_ctx.bus_sock) == 0) {
            LOG_INFO("loaded blade: %s", b->name);
            b->next = *head;
            *head = b;
            return 0;
        }
    }
    dlclose(b->handle);
    free(b);
    return -1;
}

static int load_blades(blade_t **head, const char *dir)
{
    DIR *d = opendir(dir);
    struct dirent *entry;
    char path[512];
    int count = 0;
    if (!d) return 0;
    while ((entry = readdir(d)) != NULL) {
        if (strstr(entry->d_name, ".blade") == NULL && strstr(entry->d_name, ".so") == NULL)
            continue;
        snprintf(path, sizeof(path), "%s/%s", dir, entry->d_name);
        if (blade_load(head, path) == 0) count++;
    }
    closedir(d);
    LOG_INFO("loaded %d blades", count);
    return count;
}

static void blade_run_all(blade_t *head)
{
    blade_t *b = head;
    while (b) {
        if (b->run) b->run();
        b = b->next;
    }
}

static void blade_stop_all(blade_t **head)
{
    blade_t *b = *head, *next;
    while (b) {
        next = b->next;
        if (b->stop) b->stop();
        if (b->handle) dlclose(b->handle);
        free(b);
        b = next;
    }
    *head = NULL;
}

/* ------------------------------------------------------------------ */
/* Circle Framework Implementation                                      */
/* ------------------------------------------------------------------ */

static void state_transition(weave_ctx_t *w)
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

static void weave_breathe(weave_ctx_t *w)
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

/* ------------------------------------------------------------------ */
/* Threads                                                              */
/* ------------------------------------------------------------------ */

static void *breath_thread(void *arg)
{
    weave_ctx_t *w = (weave_ctx_t *)arg;
    while (w->running) {
        if (w->state == WEAVE_STATE_BREATHING || w->state == WEAVE_STATE_SEGMENTED) {
            weave_breathe(w);
        }
        state_transition(w);
        sleep(WEAVE_HEARTBEAT_SEC);
    }
    return NULL;
}

static void *bus_thread(void *arg)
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

/* ------------------------------------------------------------------ */
/* Command Handlers                                                     */
/* ------------------------------------------------------------------ */

static int cmd_peers(void *ctx, int argc, char **argv)
{
    (void)argc; (void)argv;
    weave_ctx_t *w = (weave_ctx_t *)ctx;
    peer_t *p = w->peers;
    int count = 0;
    printf("\n%sActive Peers:%s\n", COLOR_BOLD, COLOR_RESET);
    printf("──────────────────────────────────────\n");
    while (p) {
        if (p->active) {
            time_t age = time(NULL) - p->last_seen;
            const char *tag = "";
            if (!p->lbrtynet_segment) tag = " [transport only]";
            printf("  %s%s%s @ %s:%u (age: %lds)%s%s\n",
                   COLOR_GREEN, p->id, COLOR_RESET, p->addr, p->port, (long)age,
                   p->punched ? " [punched]" : "", tag);
            count++;
        }
        p = p->next;
    }
    if (count == 0) printf("  %s(no active peers)%s\n", COLOR_YELLOW, COLOR_RESET);
    printf("\n");
    return 0;
}

static int cmd_routes(void *ctx, int argc, char **argv)
{
    (void)ctx; (void)argc; (void)argv;
    route_show();
    return 0;
}

static int cmd_emergency(void *ctx, int argc, char **argv)
{
    (void)ctx;
    if (argc < 2) {
        printf("%sUsage: emergency <message>%s\n", COLOR_YELLOW, COLOR_RESET);
        return 1;
    }
    char msg[512] = "";
    for (int i = 1; i < argc; i++) {
        if (i > 1) strncat(msg, " ", sizeof(msg) - strlen(msg) - 1);
        strncat(msg, argv[i], sizeof(msg) - strlen(msg) - 1);
    }
    emergency_send(msg);
    printf("%s🚨 Emergency broadcast sent: %s%s\n", COLOR_RED, msg, COLOR_RESET);
    return 0;
}

static int cmd_status(void *ctx, int argc, char **argv)
{
    (void)argc; (void)argv;
    weave_ctx_t *w = (weave_ctx_t *)ctx;
    time_t uptime = time(NULL) - w->start_time;
    int peer_count = 0, trusted_count = 0, segmented_count = 0;
    peer_t *p = w->peers;
    while (p) {
        if (p->active) {
            peer_count++;
            if (is_trusted(p->id, TRUST_VOUCHED)) trusted_count++;
            if (!p->lbrtynet_segment) segmented_count++;
        }
        p = p->next;
    }
    printf("\n%s══════════════════════════════════════════%s\n", COLOR_CYAN, COLOR_RESET);
    printf("%s  LBRTYnet Weave v%s — Mesh Kernel%s\n", COLOR_BOLD, WEAVE_VERSION, COLOR_RESET);
    printf("%s══════════════════════════════════════════%s\n", COLOR_CYAN, COLOR_RESET);
    printf("  Node ID:     %s\n", w->node_id);
    printf("  State:       %s%s%s\n", 
           w->state == WEAVE_STATE_BREATHING ? COLOR_GREEN : COLOR_YELLOW,
           state_names[w->state], COLOR_RESET);
    if (w->state == WEAVE_STATE_SEGMENTED) {
        printf("  Segmented until: %ld seconds\n", (long)(w->segmented_until - time(NULL)));
    }
    printf("  Uptime:      %ld seconds\n", (long)uptime);
    printf("  Peers:       %d active (%d trusted, %d transport-only)\n", 
           peer_count, trusted_count, segmented_count);
    printf("  Messages:    sent=%lu recv=%lu\n", w->msgs_sent, w->msgs_recv);
    printf("  Blades:      ");
    blade_t *b = w->blades;
    if (!b) printf("none");
    while (b) { printf("%s", b->name); b = b->next; if (b) printf(", "); }
    printf("\n");
    printf("%s══════════════════════════════════════════%s\n\n", COLOR_CYAN, COLOR_RESET);
    return 0;
}

static int cmd_circle(void *ctx, int argc, char **argv)
{
    (void)argc; (void)argv;
    weave_ctx_t *w = (weave_ctx_t *)ctx;
    printf("\n%sCircle Framework:%s\n", COLOR_BOLD, COLOR_RESET);
    printf("  Current state: %s%s%s\n", 
           w->state == WEAVE_STATE_BREATHING ? COLOR_GREEN : COLOR_YELLOW,
           state_names[w->state], COLOR_RESET);
    printf("  Wound: %s\n", w->wound[0] ? w->wound : "(none)");
    printf("  Teacher: %s\n", w->teacher[0] ? w->teacher : "(none)");
    printf("\n");
    return 0;
}

static int cmd_morph(void *ctx, int argc, char **argv)
{
    (void)argc; (void)argv;
    weave_ctx_t *w = (weave_ctx_t *)ctx;
    printf("%s🔄 Morphing...%s\n", COLOR_MAGENTA, COLOR_RESET);
    w->state = WEAVE_STATE_MORPHING;
    return 0;
}

static int cmd_bear(void *ctx, int argc, char **argv)
{
    (void)argc; (void)argv;
    weave_ctx_t *w = (weave_ctx_t *)ctx;
    printf("%s🐻 Bearing...%s\n", COLOR_YELLOW, COLOR_RESET);
    w->state = WEAVE_STATE_BEAR;
    return 0;
}

static int cmd_choose(void *ctx, int argc, char **argv)
{
    weave_ctx_t *w = (weave_ctx_t *)ctx;
    if (argc < 2) {
        printf("%sUsage: choose <path>%s\n", COLOR_YELLOW, COLOR_RESET);
        return 1;
    }
    safe_strlcpy(w->teacher, argv[1], sizeof(w->teacher));
    printf("%s✨ Chosen: %s%s\n", COLOR_GREEN, w->teacher, COLOR_RESET);
    w->state = WEAVE_STATE_CHOOSING;
    return 0;
}

static int cmd_build(void *ctx, int argc, char **argv)
{
    (void)argc; (void)argv;
    weave_ctx_t *w = (weave_ctx_t *)ctx;
    printf("%s🔨 Building...%s\n", COLOR_GREEN, COLOR_RESET);
    w->state = WEAVE_STATE_BUILDING;
    return 0;
}

static int cmd_trust(void *ctx, int argc, char **argv)
{
    weave_ctx_t *w = (weave_ctx_t *)ctx;
    if (argc < 2) {
        printf("Usage: trust list | add <node_id> [level] | remove <node_id>\n");
        printf("  level: 1=peer, 2=vouched, 3=manual (default: 3)\n");
        return 1;
    }
    if (strcmp(argv[1], "list") == 0) {
        trust_entry_t *t = w->trust_list;
        printf("\n%sTrust List:%s\n", COLOR_BOLD, COLOR_RESET);
        printf("──────────────────────────────────────\n");
        while (t) {
            printf("  %s level=%d since=%ld", t->node_id, t->level, (long)t->trusted_since);
            if (t->vouched_by[0]) printf(" vouched_by=%s", t->vouched_by);
            printf("\n");
            t = t->next;
        }
    } else if (strcmp(argv[1], "add") == 0 && argc >= 3) {
        int level = (argc >= 4) ? atoi(argv[3]) : TRUST_MANUAL;
        add_trust(argv[2], (trust_level_t)level, NULL);
        printf("✅ Added %s with level %d\n", argv[2], level);
    } else if (strcmp(argv[1], "remove") == 0 && argc >= 3) {
        trust_entry_t *t = w->trust_list, *prev = NULL;
        while (t) {
            if (strcmp(t->node_id, argv[2]) == 0) {
                if (prev) prev->next = t->next;
                else w->trust_list = t->next;
                free(t);
                printf("✅ Removed %s from trust list\n", argv[2]);
                save_trust_list();
                break;
            }
            prev = t;
            t = t->next;
        }
    }
    return 0;
}

static int cmd_blade(void *ctx, int argc, char **argv)
{
    weave_ctx_t *w = (weave_ctx_t *)ctx;
    if (argc < 2) {
        printf("Usage: blade list | load <name> | unload <name>\n");
        return 1;
    }
    if (strcmp(argv[1], "list") == 0) {
        printf("\nLoaded blades:\n");
        blade_t *b = w->blades;
        if (!b) printf("  none\n");
        while (b) {
            printf("  %s\n", b->name);
            b = b->next;
        }
    } else if (strcmp(argv[1], "load") == 0 && argc >= 3) {
        char path[512];
        snprintf(path, sizeof(path), "/opt/lbrty/blades/%s.blade", argv[2]);
        if (blade_load(&w->blades, path) == 0) {
            printf("✅ Blade %s loaded\n", argv[2]);
        } else {
            printf("❌ Failed to load %s\n", argv[2]);
        }
    }
    return 0;
}

static int cmd_quit(void *ctx, int argc, char **argv)
{
    (void)argc; (void)argv;
    weave_ctx_t *w = (weave_ctx_t *)ctx;
    printf("%s👋 Shutting down...%s\n", COLOR_YELLOW, COLOR_RESET);
    w->running = 0;
    return 0;
}

static void register_commands(command_t **head)
{
    command_t *cmd;
    #define ADD_CMD(name, handler, help) \
        cmd = calloc(1, sizeof(command_t)); \
        cmd->name = name; cmd->handler = handler; \
        cmd->help = help; cmd->next = *head; *head = cmd;
    ADD_CMD("peers", cmd_peers, "List discovered peers");
    ADD_CMD("routes", cmd_routes, "Show routing table");
    ADD_CMD("emergency", cmd_emergency, "Send emergency broadcast");
    ADD_CMD("status", cmd_status, "Show mesh status");
    ADD_CMD("circle", cmd_circle, "Show Circle Framework state");
    ADD_CMD("morph", cmd_morph, "Trigger state transition");
    ADD_CMD("bear", cmd_bear, "Acknowledge loss");
    ADD_CMD("choose", cmd_choose, "Select recovery path");
    ADD_CMD("build", cmd_build, "Rebuild connections");
    ADD_CMD("trust", cmd_trust, "Manage trusted nodes");
    ADD_CMD("blade", cmd_blade, "Manage blades (list, load)");
    ADD_CMD("quit", cmd_quit, "Exit weave");
    #undef ADD_CMD
}

static void cleanup_commands(command_t **head)
{
    command_t *cmd = *head, *next;
    while (cmd) { next = cmd->next; free(cmd); cmd = next; }
    *head = NULL;
}

/* ------------------------------------------------------------------ */
/* Terminal UI                                                          */
/* ------------------------------------------------------------------ */

static void terminal_ui(weave_ctx_t *w)
{
    fd_set readfds;
    struct timeval tv;
    char input[256];
    int input_pos = 0;
    struct termios oldt, newt;
    tcgetattr(STDIN_FILENO, &oldt);
    newt = oldt;
    newt.c_lflag &= ~(ICANON | ECHO);
    tcsetattr(STDIN_FILENO, TCSANOW, &newt);

    printf("\n%s%s══════════════════════════════════════════%s\n", COLOR_BOLD, COLOR_CYAN, COLOR_RESET);
    printf("%s%s          LBRTYnet Weave v%s — Mesh Console%s\n", COLOR_BOLD, COLOR_WHITE, WEAVE_VERSION, COLOR_RESET);
    printf("%s%s══════════════════════════════════════════%s\n", COLOR_BOLD, COLOR_CYAN, COLOR_RESET);
    printf("  Node: %s\n", w->node_id);
    printf("  State: %s%s%s\n", 
           w->state == WEAVE_STATE_BREATHING ? COLOR_GREEN : COLOR_YELLOW,
           state_names[w->state], COLOR_RESET);
    printf("\n%sCommands:%s\n", COLOR_BOLD, COLOR_RESET);
    printf("  %speers%s      - list discovered peers\n", COLOR_GREEN, COLOR_RESET);
    printf("  %sroutes%s     - show routing table\n", COLOR_GREEN, COLOR_RESET);
    printf("  %semergency%s  - send emergency broadcast\n", COLOR_RED, COLOR_RESET);
    printf("  %sstatus%s     - show mesh status\n", COLOR_GREEN, COLOR_RESET);
    printf("  %scircle%s     - show Circle Framework state\n", COLOR_CYAN, COLOR_RESET);
    printf("  %smorph%s      - trigger state transition\n", COLOR_MAGENTA, COLOR_RESET);
    printf("  %sbear%s       - acknowledge loss\n", COLOR_YELLOW, COLOR_RESET);
    printf("  %schoose%s     - select recovery path\n", COLOR_BLUE, COLOR_RESET);
    printf("  %sbuild%s      - rebuild connections\n", COLOR_GREEN, COLOR_RESET);
    printf("  %strust%s      - manage trusted nodes\n", COLOR_CYAN, COLOR_RESET);
    printf("  %sblade%s      - manage blades (list, load)\n", COLOR_CYAN, COLOR_RESET);
    printf("  %squit%s       - exit\n", COLOR_RED, COLOR_RESET);
    printf("\n> ");
    fflush(stdout);

    while (w->running) {
        FD_ZERO(&readfds);
        FD_SET(STDIN_FILENO, &readfds);
        tv.tv_sec = 1;
        tv.tv_usec = 0;
        if (select(STDIN_FILENO + 1, &readfds, NULL, NULL, &tv) <= 0) continue;
        int ch = getchar();
        if (ch == EOF) break;
        if (ch == '\n' || ch == '\r') {
            input[input_pos] = '\0';
            input_pos = 0;
            if (strlen(input) == 0) { printf("> "); fflush(stdout); continue; }
            char *argv[16];
            int argc = 0;
            char *token = strtok(input, " ");
            while (token && argc < 16) { argv[argc++] = token; token = strtok(NULL, " "); }
            if (argc > 0) {
                command_t *cmd = w->commands;
                int found = 0;
                while (cmd) {
                    if (strcmp(cmd->name, argv[0]) == 0) {
                        cmd->handler(w, argc, argv);
                        found = 1;
                        break;
                    }
                    cmd = cmd->next;
                }
                if (!found) printf("%sUnknown command: %s%s\n", COLOR_YELLOW, argv[0], COLOR_RESET);
            }
            printf("> ");
            fflush(stdout);
        } else if (ch == 127 || ch == 8) {
            if (input_pos > 0) { input_pos--; printf("\b \b"); fflush(stdout); }
        } else if (ch >= 32 && ch <= 126 && input_pos < 255) {
            input[input_pos++] = ch;
            putchar(ch);
            fflush(stdout);
        }
    }
    tcsetattr(STDIN_FILENO, TCSANOW, &oldt);
}

/* ------------------------------------------------------------------ */
/* Daemon Mode                                                          */
/* ------------------------------------------------------------------ */

static void daemonize(void)
{
    pid_t pid = fork();
    if (pid < 0) { perror("fork"); exit(1); }
    if (pid > 0) exit(0);
    setsid();
    pid = fork();
    if (pid < 0) exit(1);
    if (pid > 0) exit(0);
    chdir("/");
    close(STDIN_FILENO);
    close(STDOUT_FILENO);
    close(STDERR_FILENO);
    open("/dev/null", O_RDWR);
    dup(0); dup(0);
    umask(022);
}

static void write_pid_file(void)
{
    FILE *fp = fopen(WEAVE_PID_FILE, "w");
    if (fp) { fprintf(fp, "%d\n", getpid()); fclose(fp); }
}

static void remove_pid_file(void) { unlink(WEAVE_PID_FILE); }

static void write_status_file(void)
{
    FILE *fp = fopen(WEAVE_STATUS_FILE, "w");
    if (!fp) return;
    fprintf(fp, "version=%s\n", WEAVE_VERSION);
    fprintf(fp, "state=%s\n", state_names[g_ctx.state]);
    fprintf(fp, "pid=%d\n", getpid());
    fprintf(fp, "node_id=%s\n", g_ctx.node_id);
    peer_t *p = g_ctx.peers;
    fprintf(fp, "peers=");
    while (p) { if (p->active) fprintf(fp, "%s:%u ", p->addr, p->port); p = p->next; }
    fprintf(fp, "\n");
    fprintf(fp, "msgs_sent=%lu\n", g_ctx.msgs_sent);
    fprintf(fp, "msgs_recv=%lu\n", g_ctx.msgs_recv);
    fprintf(fp, "uptime=%ld\n", (long)(time(NULL) - g_ctx.start_time));
    fprintf(fp, "segmented=%d\n", g_ctx.state == WEAVE_STATE_SEGMENTED);
    fclose(fp);
}

/* ------------------------------------------------------------------ */
/* Signal Handling                                                      */
/* ------------------------------------------------------------------ */

static void signal_handler(int sig)
{
    if (sig == SIGINT || sig == SIGTERM) {
        LOG_INFO("received signal %d, shutting down", sig);
        g_ctx.running = 0;
    }
}

static void setup_signals(void)
{
    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = signal_handler;
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGTERM, &sa, NULL);
    signal(SIGPIPE, SIG_IGN);
}

/* ------------------------------------------------------------------ */
/* Main                                                                */
/* ------------------------------------------------------------------ */

static void print_help(const char *progname)
{
    printf("LBRTYnet Weave v%s — Mesh Kernel with Safety Protocol\n", WEAVE_VERSION);
    printf("Usage: %s [OPTIONS]\n\n", progname);
    printf("Options:\n");
    printf("  -i, --interactive  Run in interactive terminal UI\n");
    printf("  -d, --daemon       Run as daemon\n");
    printf("  -v, --verbose      Verbose output\n");
    printf("  -h, --help         Show this help\n");
}

int main(int argc, char *argv[])
{
    int interactive = 0, daemon = 0;
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "-i") == 0 || strcmp(argv[i], "--interactive") == 0) interactive = 1;
        else if (strcmp(argv[i], "-d") == 0 || strcmp(argv[i], "--daemon") == 0) daemon = 1;
        else if (strcmp(argv[i], "-v") == 0 || strcmp(argv[i], "--verbose") == 0) g_ctx.verbose = 1;
        else if (strcmp(argv[i], "-h") == 0 || strcmp(argv[i], "--help") == 0) { print_help(argv[0]); return 0; }
    }

    memset(&g_ctx, 0, sizeof(g_ctx));
    g_ctx.running = 1;
    g_ctx.state = WEAVE_STATE_INIT;
    g_ctx.bus_sock = -1;
    g_ctx.start_time = time(NULL);
    g_ctx.daemon_mode = daemon;
    g_ctx.interactive = interactive;
    g_ctx.segmented_until = 0;
    g_ctx.attack_detected = 0;
    pthread_mutex_init(&g_ctx.bus_mutex, NULL);

    ensure_dir(LBRTY_RUN, 0755);
    ensure_dir(LBRTY_LOG, 0755);
    ensure_dir(LBRTY_BLADES, 0755);
    ensure_dir(LBRTY_VAR, 0755);
    generate_node_id(g_ctx.node_id, sizeof(g_ctx.node_id));
    setup_signals();

    load_trust_list();
    add_trust(g_ctx.node_id, TRUST_MANUAL, NULL);

    if (daemon) { daemonize(); write_pid_file(); }
    bus_init();
    load_blades(&g_ctx.blades, LBRTY_BLADES);
    register_commands(&g_ctx.commands);

    pthread_create(&g_ctx.breath_thread, NULL, breath_thread, &g_ctx);
    pthread_create(&g_ctx.bus_thread, NULL, bus_thread, &g_ctx);

    LOG_INFO("weave %s started, node_id=%s", WEAVE_VERSION, g_ctx.node_id);
    LOG_INFO("Safety protocol enabled: segmentation on attack detection");
    write_status_file();

    if (interactive && !daemon) terminal_ui(&g_ctx);
    else if (!daemon) {
        printf("Weave running (PID %d). Press Ctrl+C to stop.\n", getpid());
        while (g_ctx.running) sleep(1);
    } else while (g_ctx.running) sleep(10);

    LOG_INFO("shutting down");
    g_ctx.running = 0;
    pthread_join(g_ctx.breath_thread, NULL);
    pthread_join(g_ctx.bus_thread, NULL);
    blade_stop_all(&g_ctx.blades);
    peer_cleanup(&g_ctx.peers);
    cleanup_commands(&g_ctx.commands);
    bus_close();
    remove_pid_file();
    unlink(WEAVE_STATUS_FILE);
    pthread_mutex_destroy(&g_ctx.bus_mutex);
    LOG_INFO("shutdown complete");
    return 0;
}