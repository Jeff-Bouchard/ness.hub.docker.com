/*
 * src/weave/weave_log.c
 * Logging functions
 */

#include "weave.h"

pthread_mutex_t g_log_mutex = PTHREAD_MUTEX_INITIALIZER;

void vlog_msg(const char *level, const char *fmt, va_list ap)
{
    time_t now;
    char timestamp[32];
    struct tm *tm_info;
    FILE *fp = NULL;
    va_list ap_copy;

    time(&now);
    tm_info = localtime(&now);
    strftime(timestamp, sizeof(timestamp), "%Y-%m-%d %H:%M:%S", tm_info);

    if (!g_ctx.daemon_mode || g_ctx.verbose) {
        fprintf(stderr, "[%s] %s ", timestamp, level);
        va_copy(ap_copy, ap);
        vfprintf(stderr, fmt, ap_copy);
        va_end(ap_copy);
        fprintf(stderr, "\n");
        fflush(stderr);
    }

    if (g_ctx.daemon_mode) {
        pthread_mutex_lock(&g_log_mutex);
        fp = fopen(WEAVE_LOG_FILE, "a");
        if (fp) {
            fprintf(fp, "[%s] %s ", timestamp, level);
            va_copy(ap_copy, ap);
            vfprintf(fp, fmt, ap_copy);
            va_end(ap_copy);
            fprintf(fp, "\n");
            fclose(fp);
        }
        pthread_mutex_unlock(&g_log_mutex);
    }
}

void log_msg(const char *level, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vlog_msg(level, fmt, ap);
    va_end(ap);
}

/* Wrapper functions for blade API (addressable, not macros) */
void log_info_fn(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vlog_msg("INFO", fmt, ap);
    va_end(ap);
}

void log_warn_fn(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vlog_msg("WARN", fmt, ap);
    va_end(ap);
}

void log_err_fn(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vlog_msg("ERROR", fmt, ap);
    va_end(ap);
}