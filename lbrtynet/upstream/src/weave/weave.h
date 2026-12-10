/*
 * src/weave/weave.h
 * LBRTYnet Weave — Mesh Kernel Header
 * BSD 2-Clause License
 */

#ifndef WEAVE_H
#define WEAVE_H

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

#define LBRTY_ROOT          "/opt/lbrty"
#define LBRTY_BLADES        "/opt/lbrty/blades"
#define LBRTY_RUN           "/run/lbrty"
#define LBRTY_LOG           "/var/log/lbrty"
#define LBRTY_VAR           "/var/lib/lbrty"
#define LBRTY_TRUST         LBRTY_VAR "/trust.list"

#define WEAVE_PID_FILE      LBRTY_RUN "/weave.pid"
#define WEAVE_STATUS_FILE   LBRTY_RUN "/weave.status"
#define WEAVE_LOG_FILE      LBRTY_LOG "/weave.log"

#define WEAVE_BUS_URL       "ipc:///tmp/lbrtynet.ipc"
#define WEAVE_BUS_RECV_TIMEOUT_MS 1000

#define WEAVE_HEARTBEAT_SEC     10
#define WEAVE_ANNOUNCE_SEC      300
#define WEAVE_WATCHDOG_SEC      30
#define WEAVE_PEER_EXPIRE_SEC   3600

#define SAFETY_MAX_PEER_INFLUX      50
#define SAFETY_MAX_DUPLICATE_ID     3
#define SAFETY_SEGMENT_DURATION     300
#define SAFETY_TRUST_DAYS           30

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
/* Enums                                                               */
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

typedef enum {
    TRUST_UNTRUSTED = 0,
    TRUST_PEER = 1,
    TRUST_VOUCHED = 2,
    TRUST_MANUAL = 3
} trust_level_t;

/* ------------------------------------------------------------------ */
/* Structures                                                          */
/* ------------------------------------------------------------------ */

typedef struct blade_info {
    uint32_t    abi_version;
    int         category;
    char        name[64];
    char        description[128];
    char        version[16];
    int        (*init)(void *, void *, int);
    int        (*run)(void);
    int        (*stop)(void);
    int        (*morph)(const char *);
} blade_info_t;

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
    pthread_t       blade_thread;   /* [fix] drives blade run() */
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

/* ------------------------------------------------------------------ */
/* Global Variables (extern)                                           */
/* ------------------------------------------------------------------ */

extern weave_ctx_t g_ctx;
extern pthread_mutex_t g_log_mutex;

/* ------------------------------------------------------------------ */
/* Logging Functions and Macros                                        */
/* ------------------------------------------------------------------ */

void log_msg(const char *level, const char *fmt, ...);
void vlog_msg(const char *level, const char *fmt, va_list ap);

/* Wrapper functions for blade API (addressable, not macros) */
void log_info_fn(const char *fmt, ...);
void log_warn_fn(const char *fmt, ...);
void log_err_fn(const char *fmt, ...);

#define LOG_INFO(fmt, ...)  log_msg("INFO", fmt, ##__VA_ARGS__)
#define LOG_WARN(fmt, ...)  log_msg("WARN", fmt, ##__VA_ARGS__)
#define LOG_ERR(fmt, ...)   log_msg("ERROR", fmt, ##__VA_ARGS__)
#define LOG_DBG(fmt, ...)   do { if (g_ctx.verbose) log_msg("DEBUG", fmt, ##__VA_ARGS__); } while(0)

/* ------------------------------------------------------------------ */
/* Function Prototypes                                                 */
/* ------------------------------------------------------------------ */

/* Utilities */
size_t safe_strlcpy(char *dst, const char *src, size_t size);
int ensure_dir(const char *path, mode_t mode);
void generate_node_id(char *out, size_t len);

/* Trust Management */
int load_trust_list(void);
int save_trust_list(void);
int is_trusted(const char *node_id, trust_level_t min_level);
void add_trust(const char *node_id, trust_level_t level, const char *vouched_by);

/* Safety Protocol */
void reset_influx_tracking(void);
int count_recent_peers(int seconds);
int has_duplicate_node_ids(void);
int detect_attack(void);
void segment_network(void);
void try_reintegrate(void);

/* BUS */
int bus_init(void);
void bus_close(void);
int weave_bus_send(const char *topic, const char *msg);
int bus_recv(char *buf, int len);

/* Peer Management */
int peers_count(void);
peer_t *peer_find(peer_t *head, const char *addr, uint16_t port);
peer_t *peer_add(peer_t **head, const char *id, const char *addr, uint16_t port);
void peer_expire(peer_t **head);
void peer_cleanup(peer_t **head);

/* Routing */
int route_add(const char *dest, const char *gateway, const char *iface);
int route_del(const char *dest);
void route_show(void);

/* Emergency Broadcast */
void emergency_send(const char *msg);
void emergency_recv(const char *sender, const char *msg);
void emergency_retry(void);

/* Blades */
int blade_load(blade_t **head, const char *path);
int load_blades(blade_t **head, const char *dir);
void blade_run_all(blade_t *head);
void blade_stop_all(blade_t **head);

/* Circle Framework */
void state_transition(weave_ctx_t *w);
void weave_breathe(weave_ctx_t *w);

/* Threads */
void *breath_thread(void *arg);
void *bus_thread(void *arg);
void *blade_thread(void *arg);

/* Commands */
int cmd_peers(void *ctx, int argc, char **argv);
int cmd_routes(void *ctx, int argc, char **argv);
int cmd_emergency(void *ctx, int argc, char **argv);
int cmd_status(void *ctx, int argc, char **argv);
int cmd_circle(void *ctx, int argc, char **argv);
int cmd_morph(void *ctx, int argc, char **argv);
int cmd_bear(void *ctx, int argc, char **argv);
int cmd_choose(void *ctx, int argc, char **argv);
int cmd_build(void *ctx, int argc, char **argv);
int cmd_trust(void *ctx, int argc, char **argv);
int cmd_blade(void *ctx, int argc, char **argv);
int cmd_quit(void *ctx, int argc, char **argv);

void register_commands(command_t **head);
void cleanup_commands(command_t **head);

/* UI */
void terminal_ui(weave_ctx_t *w);

/* Daemon */
void daemonize(void);
void write_pid_file(void);
void remove_pid_file(void);
void write_status_file(void);

/* Signals */
void signal_handler(int sig);
void setup_signals(void);

#endif /* WEAVE_H */