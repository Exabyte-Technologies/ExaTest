#!/bin/bash
set -euo pipefail
if [[ -f /run/exatest-runner/judge0.conf ]]; then
    cp /run/exatest-runner/judge0.conf /judge0.conf
    chmod 444 /judge0.conf
fi
if [[ "${EXATEST_RUNNER_WORKER:-0}" == "1" ]]; then
    if [[ ! -e /sys/fs/cgroup/cgroup.controllers ]]; then
        echo 'ExaTest runner requires Linux cgroup v2. No program was executed.' >&2
        exit 1
    fi
    # Delegate only this container's private cgroup subtree. No host filesystem,
    # Docker socket, application database or media volume is mounted here.
    mkdir -p /sys/fs/cgroup/exatest-supervisor
    while read -r process; do
        echo "$process" > /sys/fs/cgroup/exatest-supervisor/cgroup.procs
    done < /sys/fs/cgroup/cgroup.procs
    controllers=''
    for control in cpuset cpu memory pids; do
        if grep -qw "$control" /sys/fs/cgroup/cgroup.controllers; then
            controllers+="+$control "
        fi
    done
    echo "$controllers" > /sys/fs/cgroup/cgroup.subtree_control
    mkdir -p /sys/fs/cgroup/exatest-isolate
    echo "$controllers" > /sys/fs/cgroup/exatest-isolate/cgroup.subtree_control
    mkdir -p /var/local/lib/isolate /run/isolate/locks
    isolate --check-config >/dev/null
fi
exec runuser -u judge0 -- /api/docker-entrypoint.sh "$@"
