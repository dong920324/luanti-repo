#!/usr/bin/env bash
# Read-only, authorized team EC2 via SSM only. No installation or config changes.
set -eu
printf '\n=== Host ===\n'
cat /etc/os-release
uname -m
free -h
world=/opt/luanti/data/.minetest/worlds/world
if sudo test -d "$world"; then
  sudo findmnt -T "$world" -o TARGET,SOURCE,FSTYPE
  sudo df -hT "$world"
else
  echo "World path not found; ask R2"
fi
printf '\n=== CloudWatch Agent ===\n'
rpm -q amazon-cloudwatch-agent || true
systemctl is-active amazon-cloudwatch-agent || true
if [ -x /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl ]; then
  sudo /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a status || true
fi
printf '\n=== Luanti container ===\n'
if command -v docker >/dev/null 2>&1; then
  sudo docker ps --format '{{.Names}} {{.Image}} {{.Ports}}'
  if sudo docker inspect --format '{{.State.Running}}' luanti-server 2>/dev/null | grep -qx true; then
    sudo docker inspect --format '{{range .Mounts}}{{println .Source .Destination}}{{end}}' luanti-server
    sudo docker inspect --format '{{json .NetworkSettings.Ports}}' luanti-server
    sudo docker exec luanti-server sh -c 'wget -qO- -T 3 http://127.0.0.1:30000/metrics | grep -E "^# (HELP|TYPE) minetest_core_player_number |^minetest_core_player_number "'
  fi
fi
printf '\n=== END (no changes) ===\n'
