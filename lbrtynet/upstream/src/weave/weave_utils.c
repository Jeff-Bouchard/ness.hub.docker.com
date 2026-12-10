/*
 * src/weave/weave_utils.c
 * Utility functions
 */

#include "weave.h"

size_t safe_strlcpy(char *dst, const char *src, size_t size)
{
    size_t i;
    if (!size) return 0;
    for (i = 0; i < size - 1 && src[i]; i++)
        dst[i] = src[i];
    dst[i] = '\0';
    return i;
}

int ensure_dir(const char *path, mode_t mode)
{
    struct stat st;
    if (stat(path, &st) == 0) {
        if (S_ISDIR(st.st_mode)) return 0;
        return -1;
    }
    return mkdir(path, mode);
}

void generate_node_id(char *out, size_t len)
{
    struct ifaddrs *ifa, *p;
    FILE *fp;
    char mac[32];

    if (getifaddrs(&ifa) == 0) {
        for (p = ifa; p; p = p->ifa_next) {
            if (!p->ifa_name) continue;
            if (strcmp(p->ifa_name, "lo") == 0) continue;
            char path[128];
            snprintf(path, sizeof(path), "/sys/class/net/%s/address", p->ifa_name);
            fp = fopen(path, "r");
            if (fp) {
                if (fgets(mac, sizeof(mac), fp)) {
                    char *src = mac, *dst = out;
                    while (*src && (size_t)(dst - out) < len - 1) {
                        if (*src != ':' && *src != '\n') *dst++ = *src;
                        src++;
                    }
                    *dst = '\0';
                    fclose(fp);
                    freeifaddrs(ifa);
                    return;
                }
                fclose(fp);
            }
        }
        freeifaddrs(ifa);
    }
    snprintf(out, len, "weave-%d", (int)getpid());
}