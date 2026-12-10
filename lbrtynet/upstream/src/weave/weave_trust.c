/*
 * src/weave/weave_trust.c
 * Trust management and safety protocol
 */

#include "weave.h"

void reset_influx_tracking(void)
{
    memset(g_ctx.peer_influx, 0, sizeof(g_ctx.peer_influx));
    g_ctx.influx_count = 0;
    g_ctx.last_influx_reset = time(NULL);
}

int count_recent_peers(int seconds)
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

int has_duplicate_node_ids(void)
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

int detect_attack(void)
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

void segment_network(void)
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

void try_reintegrate(void)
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

int load_trust_list(void)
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

int save_trust_list(void)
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

int is_trusted(const char *node_id, trust_level_t min_level)
{
    trust_entry_t *t;
    for (t = g_ctx.trust_list; t; t = t->next) {
        if (strcmp(t->node_id, node_id) == 0) {
            return t->level >= min_level;
        }
    }
    return 0;
}

void add_trust(const char *node_id, trust_level_t level, const char *vouched_by)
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
