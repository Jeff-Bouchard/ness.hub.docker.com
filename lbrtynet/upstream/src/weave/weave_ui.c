/*
 * src/weave/weave_ui.c
 * Terminal UI and command handlers
 */

#include "weave.h"
#include <termios.h>

/* Command Handlers */

int cmd_peers(void *ctx, int argc, char **argv)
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

int cmd_routes(void *ctx, int argc, char **argv)
{
    (void)ctx; (void)argc; (void)argv;
    route_show();
    return 0;
}

int cmd_emergency(void *ctx, int argc, char **argv)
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

int cmd_status(void *ctx, int argc, char **argv)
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

int cmd_circle(void *ctx, int argc, char **argv)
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

int cmd_morph(void *ctx, int argc, char **argv)
{
    (void)argc; (void)argv;
    weave_ctx_t *w = (weave_ctx_t *)ctx;
    printf("%s🔄 Morphing...%s\n", COLOR_MAGENTA, COLOR_RESET);
    w->state = WEAVE_STATE_MORPHING;
    return 0;
}

int cmd_bear(void *ctx, int argc, char **argv)
{
    (void)argc; (void)argv;
    weave_ctx_t *w = (weave_ctx_t *)ctx;
    printf("%s🐻 Bearing...%s\n", COLOR_YELLOW, COLOR_RESET);
    w->state = WEAVE_STATE_BEAR;
    return 0;
}

int cmd_choose(void *ctx, int argc, char **argv)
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

int cmd_build(void *ctx, int argc, char **argv)
{
    (void)argc; (void)argv;
    weave_ctx_t *w = (weave_ctx_t *)ctx;
    printf("%s🔨 Building...%s\n", COLOR_GREEN, COLOR_RESET);
    w->state = WEAVE_STATE_BUILDING;
    return 0;
}

int cmd_trust(void *ctx, int argc, char **argv)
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

int cmd_blade(void *ctx, int argc, char **argv)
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

int cmd_quit(void *ctx, int argc, char **argv)
{
    (void)argc; (void)argv;
    weave_ctx_t *w = (weave_ctx_t *)ctx;
    printf("%s👋 Shutting down...%s\n", COLOR_YELLOW, COLOR_RESET);
    w->running = 0;
    return 0;
}

void register_commands(command_t **head)
{
    command_t *cmd;

    cmd = calloc(1, sizeof(command_t));
    cmd->name = "peers";
    cmd->handler = cmd_peers;
    cmd->help = "List discovered peers";
    cmd->next = *head;
    *head = cmd;

    cmd = calloc(1, sizeof(command_t));
    cmd->name = "routes";
    cmd->handler = cmd_routes;
    cmd->help = "Show routing table";
    cmd->next = *head;
    *head = cmd;

    cmd = calloc(1, sizeof(command_t));
    cmd->name = "emergency";
    cmd->handler = cmd_emergency;
    cmd->help = "Send emergency broadcast";
    cmd->next = *head;
    *head = cmd;

    cmd = calloc(1, sizeof(command_t));
    cmd->name = "status";
    cmd->handler = cmd_status;
    cmd->help = "Show mesh status";
    cmd->next = *head;
    *head = cmd;

    cmd = calloc(1, sizeof(command_t));
    cmd->name = "circle";
    cmd->handler = cmd_circle;
    cmd->help = "Show Circle Framework state";
    cmd->next = *head;
    *head = cmd;

    cmd = calloc(1, sizeof(command_t));
    cmd->name = "morph";
    cmd->handler = cmd_morph;
    cmd->help = "Trigger state transition";
    cmd->next = *head;
    *head = cmd;

    cmd = calloc(1, sizeof(command_t));
    cmd->name = "bear";
    cmd->handler = cmd_bear;
    cmd->help = "Acknowledge loss";
    cmd->next = *head;
    *head = cmd;

    cmd = calloc(1, sizeof(command_t));
    cmd->name = "choose";
    cmd->handler = cmd_choose;
    cmd->help = "Select recovery path";
    cmd->next = *head;
    *head = cmd;

    cmd = calloc(1, sizeof(command_t));
    cmd->name = "build";
    cmd->handler = cmd_build;
    cmd->help = "Rebuild connections";
    cmd->next = *head;
    *head = cmd;

    cmd = calloc(1, sizeof(command_t));
    cmd->name = "trust";
    cmd->handler = cmd_trust;
    cmd->help = "Manage trusted nodes";
    cmd->next = *head;
    *head = cmd;

    cmd = calloc(1, sizeof(command_t));
    cmd->name = "blade";
    cmd->handler = cmd_blade;
    cmd->help = "Manage blades (list, load)";
    cmd->next = *head;
    *head = cmd;

    cmd = calloc(1, sizeof(command_t));
    cmd->name = "quit";
    cmd->handler = cmd_quit;
    cmd->help = "Exit weave";
    cmd->next = *head;
    *head = cmd;
}

void cleanup_commands(command_t **head)
{
    command_t *cmd = *head, *next;
    while (cmd) {
        next = cmd->next;
        free(cmd);
        cmd = next;
    }
    *head = NULL;
}

/* Terminal UI */

void terminal_ui(weave_ctx_t *w)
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

        if (select(STDIN_FILENO + 1, &readfds, NULL, NULL, &tv) <= 0) {
            continue;
        }

        int ch = getchar();
        if (ch == EOF) break;

        if (ch == '\n' || ch == '\r') {
            input[input_pos] = '\0';
            input_pos = 0;

            if (strlen(input) == 0) {
                printf("> ");
                fflush(stdout);
                continue;
            }

            char *argv[16];
            int argc = 0;
            char *token = strtok(input, " ");
            while (token && argc < 16) {
                argv[argc++] = token;
                token = strtok(NULL, " ");
            }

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
                if (!found) {
                    printf("%sUnknown command: %s%s\n", COLOR_YELLOW, argv[0], COLOR_RESET);
                }
            }
            printf("> ");
            fflush(stdout);
        } else if (ch == 127 || ch == 8) {
            if (input_pos > 0) {
                input_pos--;
                printf("\b \b");
                fflush(stdout);
            }
        } else if (ch >= 32 && ch <= 126 && input_pos < 255) {
            input[input_pos++] = ch;
            putchar(ch);
            fflush(stdout);
        }
    }

    tcsetattr(STDIN_FILENO, TCSANOW, &oldt);
}