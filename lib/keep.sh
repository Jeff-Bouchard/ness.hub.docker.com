#!/bin/sh
# NESS in Docker, on Linux: two things Docker does not do by itself.
#  - After a restart it starts all containers at once and does not try again. LBRTYnet holds the network the others share:
#    whoever comes before it fails and stays off. For the first ten minutes this starts what failed, the network first.
#  - When LBRTYnet alone starts again, the others keep running in the old network, which leads nowhere. This moves them over.
# It starts and restarts the containers of this one project, and nothing else. What somebody stopped stays stopped.
#   keep.sh <compose project>      run by ness-containers.service, from root's own copy (lib/doctor.sh puts it there)
[ -n "${1:-}" ] || exit 2
AGE=0
round() {
  ids="$(docker ps -aq --no-trunc --filter "label=com.docker.compose.project=$1" 2>/dev/null)" || return 1
  [ -n "$ids" ] || return 0
  # shellcheck disable=SC2086
  all="$(docker inspect -f '{{.Id}} {{.Name}} {{.State.Pid}} {{or .HostConfig.RestartPolicy.Name "no"}} {{if .State.Error}}failed{{else}}-{{end}} {{.HostConfig.NetworkMode}}' $ids 2>/dev/null)" || return 0
  printf '%s\n' "$all" | while read -r id name pid policy err net; do
    holder="${net#container:}"; at=""
    [ "$holder" = "$net" ] || at="$(printf '%s\n' "$all" | awk -v i="$holder" '$1 == i { print $3 }')"      # its process, 0 when it is off
    if [ "$pid" = 0 ]; then
      [ "$AGE" -lt 600 ] && [ "$err" = failed ] && [ "$policy" != no ] || continue
      [ "$holder" = "$net" ] || [ "${at:-0}" != 0 ] || continue
      docker start "$id" >/dev/null 2>&1 && echo "${name#/}: Docker could not start it, now it runs"
    elif [ "${at:-0}" != 0 ]; then
      mine="$(readlink "/proc/$pid/ns/net")"; now="$(readlink "/proc/$at/ns/net")"
      [ -n "$mine" ] && [ -n "$now" ] && [ "$mine" != "$now" ] || continue
      docker restart "$id" >/dev/null 2>&1 && echo "${name#/}: it was in a network that is gone, now it is in the new one"
    fi
  done
}
while :; do
  if round "$1"; then n=$((AGE < 600 ? 5 : 20)); AGE=$((AGE + n)); else n=5 AGE=0; fi      # Docker itself is not there (yet)
  sleep "$n"
done
