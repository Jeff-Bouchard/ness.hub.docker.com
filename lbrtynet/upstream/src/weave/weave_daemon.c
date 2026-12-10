/*
 * src/weave/weave_daemon.c
 * Daemon mode and signal handling
 */

#include "weave.h"

void daemonize(void)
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

void write_pid_file(void)
{
    FILE *fp = fopen(WEAVE_PID_FILE, "w");
    if (fp) { fprintf(fp, "%d\n", getpid()); fclose(fp); }
}

void remove_pid_file(void)
{
    unlink(WEAVE_PID_FILE);
}

void write_status_file(void)
{
    /* [fix] write to a temp file and rename(), so a reader (the
     * healthcheck) never sees a half-written status file. */
    char tmp[sizeof(WEAVE_STATUS_FILE) + 8];
    snprintf(tmp, sizeof(tmp), "%s.tmp", WEAVE_STATUS_FILE);
    FILE *fp = fopen(tmp, "w");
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
    rename(tmp, WEAVE_STATUS_FILE);
}

void signal_handler(int sig)
{
    if (sig == SIGINT || sig == SIGTERM) {
        LOG_INFO("received signal %d, shutting down", sig);
        g_ctx.running = 0;
    }
}

void setup_signals(void)
{
    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = signal_handler;
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGTERM, &sa, NULL);
    signal(SIGPIPE, SIG_IGN);
}