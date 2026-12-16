#!/bin/bash
# Keeps the SSH tunnel to the GPU server open (compose service tunnel, docker/compose/pi-nav.yml): the model
# server listens on localhost there (no authentication), and this makes it 127.0.0.1:$NAV_TUNNEL_PORT on the Pi.
# Key login only. The host key must already be in ~/.ssh/known_hosts: `make nav-ssh-setup` does both.
set -u

if [ -z "${GPU_SSH}" ]; then
    echo "GPU_SSH is not set: put user@host of the GPU server in .env, then make nav-up"
    exec sleep infinity
fi
key=$(ls /ssh/id_ed25519 /ssh/id_ecdsa /ssh/id_rsa 2>/dev/null | head -1)
opts=(-F /dev/null -i "${key}" -o UserKnownHostsFile=/ssh/known_hosts -o StrictHostKeyChecking=yes
      -o BatchMode=yes -o ConnectTimeout=10 -o LogLevel=ERROR)
cmd=(ssh "${opts[@]}" -N -p "${GPU_SSH_PORT}"
     -o ExitOnForwardFailure=yes -o ServerAliveInterval=5 -o ServerAliveCountMax=3
     -L "127.0.0.1:${NAV_TUNNEL_PORT}:127.0.0.1:${GPU_SERVER_PORT}")
# ProxyCommand rather than -J: -J's inner ssh would not get the options above
[ -n "${GPU_SSH_JUMP}" ] && cmd+=(-o "ProxyCommand=ssh ${opts[*]} -W %h:%p ${GPU_SSH_JUMP}")

trap 'kill "${pid:-}" 2>/dev/null; exit 0' TERM INT
while true; do
    echo "connecting to ${GPU_SSH} ..."
    "${cmd[@]}" "${GPU_SSH}" & pid=$!
    wait "${pid}"
    echo "tunnel closed (exit $?), again in 3 s"
    sleep 3 & wait $!
done
