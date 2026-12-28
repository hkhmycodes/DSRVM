#!/usr/bin/env bash
# Start ovsdb-server + ovs-vswitchd with the userspace (netdev) datapath.
# No kernel module and no Mininet needed.  Run as root (or with sudo).
# Idempotent: does nothing if ovs-vswitchd already answers.
set -euo pipefail
if ovs-vsctl --timeout=3 show >/dev/null 2>&1; then
  echo "OVS already running: $(ovs-vswitchd --version | head -1)"; exit 0
fi
mkdir -p /var/run/openvswitch /var/log/openvswitch /etc/openvswitch
[ -f /etc/openvswitch/conf.db ] || \
  ovsdb-tool create /etc/openvswitch/conf.db /usr/share/openvswitch/vswitch.ovsschema
ovsdb-server --remote=punix:/var/run/openvswitch/db.sock \
  --remote=db:Open_vSwitch,Open_vSwitch,manager_options \
  --pidfile --detach --log-file
ovs-vsctl --no-wait init
ovs-vswitchd --pidfile --detach --log-file
sleep 2
ovs-vsctl --timeout=5 show >/dev/null && echo "OVS started: $(ovs-vswitchd --version | head -1)"
