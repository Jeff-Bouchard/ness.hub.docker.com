/*
 * Copyright (c) 2025 Freedom Exchange (FRX)
 * All rights reserved.
 *
 * Redistribution and use in source and binary forms, with or without
 * modification, are permitted provided that the following conditions are met:
 *
 * 1. Redistributions of source code must retain the above copyright notice,
 *    this list of conditions and the following disclaimer.
 *
 * 2. Redistributions in binary form must reproduce the above copyright notice,
 *    this list of conditions and the following disclaimer in the documentation
 *    and/or other materials provided with the distribution.
 *
 * THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
 * AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
 * IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
 * ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
 * LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
 * CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
 * SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
 * INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
 * CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
 * ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
 * POSSIBILITY OF SUCH DAMAGE.
 *
 * peerd.h
 * LBRTYnet peer discovery responder - public interface
 *
 * Listens for LBRTY DISCOVER broadcast packets from blackbox nodes
 * that cannot reach home. Responds with the URL of the last known
 * good manifest cached by this node, allowing the requesting node
 * to bootstrap from a neighbour rather than the internet.
 *
 * Also maintains a local peer registry - a list of known nodes on
 * the local network segment with their last seen time and address.
 *
 * Protocol (UDP port 42424):
 *
 *   Discovery request (broadcast):
 *     "LBRTY DISCOVER <version>"
 *
 *   Discovery response (unicast back to requester):
 *     "LBRTY PEER <manifest_url>"
 *
 *   Peer announce (periodic broadcast, node advertising itself):
 *     "LBRTY ANNOUNCE <version> <node_id>"
 *
 *   Peer list request:
 *     "LBRTY PEERS"
 *
 *   Peer list response:
 *     "LBRTY PEERLIST <ip>:<port> <ip>:<port> ..."
 */

#ifndef LBRTY_PEERD_H
#define LBRTY_PEERD_H

#include <stdint.h>
#include <time.h>
#include <netinet/in.h>
#include "../stun/stun.h"
#include "../punch/punch.h"

/* ------------------------------------------------------------------ */
/* Constants                                                            */
/* ------------------------------------------------------------------ */

#define PEERD_PORT              42424
#define PEERD_BUF_SIZE          512
#define PEERD_MAX_PEERS         64
#define PEERD_NODE_ID_LEN       32
#define PEERD_URL_LEN           512
#define PEERD_PEER_TTL_SEC      3600    /* expire peers after 1 hour   */
#define PEERD_ANNOUNCE_SEC      300     /* announce self every 5 min   */
#define PEERD_VERSION_LEN       16

/* protocol message prefixes */
#define MSG_DISCOVER    "LBRTY DISCOVER"
#define MSG_PEER        "LBRTY PEER"
#define MSG_ANNOUNCE    "LBRTY ANNOUNCE"
#define MSG_PEERS       "LBRTY PEERS"
#define MSG_PEERLIST    "LBRTY PEERLIST"
#define MSG_PUNCH       "LBRTY PUNCH"   /* request hole punch          */
#define MSG_EXT         "LBRTY EXT"     /* share external addr         */

/* STUN/punch integration constants */
#define PEERD_STUN_INTERVAL_SEC 1800    /* re-query STUN every 30 min  */
#define PEERD_PUNCH_TIMEOUT_SEC   30    /* hole punch timeout          */

/* ------------------------------------------------------------------ */
/* Peer registry entry                                                  */
/* ------------------------------------------------------------------ */

typedef struct {
    struct sockaddr_in addr;            /* LAN address                 */
    char               node_id[PEERD_NODE_ID_LEN];
    char               version[PEERD_VERSION_LEN];
    char               ext_ip[STUN_IP_MAX]; /* external (NAT'd) IP     */
    uint16_t           ext_port;            /* external UDP port        */
    int                punched;             /* hole punch established   */
    int                udp_sock;            /* punched UDP sock, or -1  */
    time_t             last_seen;
    int                active;
} peer_entry_t;

/* ------------------------------------------------------------------ */
/* Daemon configuration                                                 */
/* ------------------------------------------------------------------ */

typedef struct {
    uint16_t    port;           /* listen port (default 42424)         */
    const char *manifest_url;   /* URL to advertise to discoverers     */
    const char *cache_path;     /* local cached manifest path          */
    const char *node_id;        /* this node's identifier              */
    const char *version;        /* lbrtynet version string             */
    const char *registry_path;  /* where to persist peer list          */
    const char *stun_conf;      /* path to stun.conf, NULL = defaults  */
    int         daemonize;      /* fork to background                  */
    int         verbose;
    int         enable_punch;   /* attempt NAT hole punching           */
} peerd_cfg_t;

/* ------------------------------------------------------------------ */
/* Return codes                                                         */
/* ------------------------------------------------------------------ */

#define PEERD_OK            0
#define PEERD_ERR_STUN     -4
#define PEERD_ERR_PUNCH    -5
#define PEERD_ERR_SOCKET   -1
#define PEERD_ERR_BIND     -2
#define PEERD_ERR_CONFIG   -3

/* ------------------------------------------------------------------ */
/* Public API                                                           */
/* ------------------------------------------------------------------ */

/*
 * peerd_run()
 * Start the peer discovery responder. Blocks indefinitely.
 * Call after peerd_cfg_t is populated.
 */
int peerd_run(const peerd_cfg_t *cfg);

/*
 * peerd_node_id()
 * Generate a stable node ID from the machine's MAC address.
 * Falls back to a random ID if MAC is not readable.
 * Writes up to len bytes into out.
 */
void peerd_node_id(char *out, size_t len);

#endif /* LBRTY_PEERD_H */
