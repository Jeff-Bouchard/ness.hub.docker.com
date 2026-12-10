/*
 * src/weave/weave_main.c
 * Main entry point, initialization, daemon, signals
 */

#include "weave.h"

weave_ctx_t g_ctx;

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
    pthread_create(&g_ctx.blade_thread, NULL, blade_thread, &g_ctx);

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
    pthread_join(g_ctx.blade_thread, NULL);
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