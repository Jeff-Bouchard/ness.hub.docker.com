/*
 * src/weave/weave_peer.c
 * Peer management
 */

#include "weave.h"

int peers_count(void)
{
    int count = 0;
    peer_t *p = g_ctx.peers;
    while (p) {
        if (p->active) count++;
        p = p->next;
    }
    return count;
}

peer_t *peer_find(peer_t *head, const char *addr, uint16_t port)
{
    peer_t *p = head;
    while (p) {
        if (p->active && strcmp(p->addr, addr) == 0 && p->port == port)
            return p;
        p = p->next;
    }
    return NULL;
}

peer_t *peer_add(peer_t **head, const char *id, const char *addr, uint16_t port)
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

void peer_expire(peer_t **head)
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

void peer_cleanup(peer_t **head)
{
    peer_t *p = *head, *next;
    while (p) {
        next = p->next;
        free(p);
        p = next;
    }
    *head = NULL;
}