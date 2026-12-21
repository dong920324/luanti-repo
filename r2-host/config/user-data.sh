#!/bin/bash
# 24in
# Amazon Linux 2023. For a NEW instance with an encrypted gp3 root disk only.
set -euo pipefail

repo=/opt/luanti-repo
revision=2b7e795d9efebcbcc006c3ed7fcc6a333bb6e4cd
for path in "$repo" /opt/luanti /var/lib/docker/containers; do
  if [[ -e "$path" || -L "$path" ]]; then
    echo "Existing host data at $path. Stopping before installation." >&2
    exit 1
  fi
done

dnf install -y git docker
export GIT_TERMINAL_PROMPT=0
git clone --no-checkout --single-branch --branch luanti-game-server \
  https://github.com/dong920324/luanti-repo.git "$repo"
git -C "$repo" rev-parse --show-toplevel
git -C "$repo" checkout --detach "$revision"

systemctl enable --now docker
bash "$repo/r2-host/config/start.sh"
# On the first run Luanti needs time to write world.mt.
for attempt in {1..30}; do
  if [[ -s /opt/luanti/data/.minetest/worlds/world/world.mt ]]; then
    break
  fi
  sleep 2
done
bash "$repo/r2-host/check.sh"
