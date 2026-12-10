/*
 * src/weave/weave_blade.c
 * Blade loading and management
 */

#include "weave.h"

/* Internal type for blade OS API */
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

/* [fix] Blades call os->get_node_id(). Upstream cast the g_ctx.node_id
 * char array to a function pointer, so the first call jumped into the
 * string bytes and crashed. Provide a real accessor. */
static const char *blade_get_node_id(void)
{
    return g_ctx.node_id;
}

int blade_load(blade_t **head, const char *path)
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

    /* Use the real blade_info_t type from weave.h */
    blade_info_t *info = (blade_info_t *)dlsym(b->handle, "blade_info");
    if (!info) {
        LOG_ERR("blade %s missing blade_info", b->name);
        dlclose(b->handle);
        free(b);
        return -1;
    }

    b->init = info->init;
    b->run = info->run;
    b->stop = info->stop;

    /* [fix] Blades keep the os pointer they are given (peerd stores it
     * in g_os and calls through it from run()). Upstream built this table on
     * blade_load()'s stack, so the pointer dangled as soon as blade_load()
     * returned and the first run() jumped to a stale slot. One table per
     * process, with static storage, outlives every blade. */
    static blade_os_t blade_os;
    blade_os.log_info = log_info_fn;
    blade_os.log_warn = log_warn_fn;
    blade_os.log_err = log_err_fn;
    blade_os.bus_send = weave_bus_send;
    blade_os.bus_recv = bus_recv;
    blade_os.get_node_id = blade_get_node_id;
    blade_os.node_context = &g_ctx;
    blade_os.bus_sock = g_ctx.bus_sock;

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

int load_blades(blade_t **head, const char *dir)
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

void blade_run_all(blade_t *head)
{
    blade_t *b = head;
    while (b) {
        if (b->run) b->run();
        b = b->next;
    }
}

void blade_stop_all(blade_t **head)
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