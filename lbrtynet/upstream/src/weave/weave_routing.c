/*
 * src/weave/weave_routing.c
 * Mesh routing via iproute2
 */

#include "weave.h"

int route_add(const char *dest, const char *gateway, const char *iface)
{
    char cmd[256];
    snprintf(cmd, sizeof(cmd), "ip route add %s via %s dev %s 2>/dev/null", dest, gateway, iface);
    int rc = system(cmd);
    if (rc == 0) LOG_INFO("route added: %s via %s dev %s", dest, gateway, iface);
    else LOG_WARN("route add failed: %s", dest);
    return rc;
}

int route_del(const char *dest)
{
    char cmd[256];
    snprintf(cmd, sizeof(cmd), "ip route del %s 2>/dev/null", dest);
    return system(cmd);
}

void route_show(void)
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