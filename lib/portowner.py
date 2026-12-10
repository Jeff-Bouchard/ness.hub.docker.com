#!/usr/bin/env python3
"""lib/portowner.py PORT — who holds a local TCP/UDP port, read straight from the kernel (/proc).

Prints one line per holding process:  pid<TAB>comm<TAB>unit<TAB>scope<TAB>cmdline
  unit   the systemd unit owning the process (from /proc/<pid>/cgroup), or "-"
  scope  "system", "user:<uid>" (a unit of that user's systemd manager) or "-"
Exit 0 if something holds the port, 1 if nothing does, 2 if /proc is not available (not Linux).
Run as root to see every process; as a normal user, other users' processes stay invisible.
"""
import os
import sys


def listening_inodes(port):
    hexport = "%04X" % port
    inodes = set()
    for name, listen_only in (("tcp", True), ("tcp6", True), ("udp", False), ("udp6", False)):
        path = "/proc/net/" + name
        try:
            with open(path, encoding="ascii") as fh:
                next(fh)
                for line in fh:
                    f = line.split()
                    if len(f) < 10 or not f[1].endswith(":" + hexport):
                        continue
                    if listen_only and f[3] != "0A":      # 0A = LISTEN
                        continue
                    if f[9] != "0":
                        inodes.add(f[9])
        except OSError:
            continue
    return inodes


def unit_of(pid):
    try:
        with open("/proc/%s/cgroup" % pid, encoding="utf-8", errors="replace") as fh:
            path = fh.read().strip().splitlines()[-1].split(":", 2)[-1]
    except (OSError, IndexError):
        return "-", "-"
    parts = [p for p in path.split("/") if p]
    scope = "system"
    for p in parts:
        if p.startswith("user@") and p.endswith(".service"):
            scope = "user:" + p[5:-8]
    for p in reversed(parts):
        if p.endswith(".service") or p.endswith(".scope"):
            return p, scope
    return "-", "-"


def main():
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        print(__doc__.strip().splitlines()[0], file=sys.stderr)
        return 2
    if not os.path.isdir("/proc/net"):
        return 2
    want = {"socket:[%s]" % i for i in listening_inodes(int(sys.argv[1]))}
    if not want:
        return 1
    found = 0
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        fddir = "/proc/%s/fd" % pid
        try:
            links = {os.readlink(os.path.join(fddir, fd)) for fd in os.listdir(fddir)}
        except OSError:
            continue
        if not links & want:
            continue
        try:
            with open("/proc/%s/comm" % pid, encoding="utf-8", errors="replace") as fh:
                comm = fh.read().strip()
            with open("/proc/%s/cmdline" % pid, "rb") as fh:
                cmd = fh.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()[:200]
        except OSError:
            comm, cmd = "?", ""
        unit, scope = unit_of(pid)
        print("%s\t%s\t%s\t%s\t%s" % (pid, comm, unit, scope, cmd))
        found += 1
    # the port is held but by nobody we may look at (another user's process, as non-root)
    if not found:
        print("?\t?\t-\t-\t(held by a process this user cannot see)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
