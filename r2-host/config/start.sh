#!/bin/bash
# 24in
# Initial deployment only. Never replace an existing container or world.
set -euo pipefail

name=luanti-server
base=/opt/luanti
image=ghcr.io/luanti-org/luanti:5.18.1
game_commit=9e895af6e9feb98332fa1a778001442f5669bc20
config_dir=$(cd -- "$(dirname -- "$0")" && pwd)

if [[ -e "$base" || -L "$base" ]]; then
  echo "Refusing to overwrite $base. Use the R2 inspection checklist." >&2
  exit 1
fi
existing=$(docker container ls --all --filter "name=^/$name$" --format '{{.Names}}')
if [[ -n "$existing" ]]; then
  echo "Container $name already exists. No changes made." >&2
  exit 1
fi

test -s "$config_dir/minetest.conf"
docker pull "$image"
mkdir "$base"
install -d -m 0755 "$base/config" "$base/games" "$base/mods"
install -m 0644 "$config_dir/minetest.conf" "$base/config/minetest.conf"
install -d -m 0750 -o 30000 -g 30000 "$base/data" "$base/data/.minetest"
install -d -m 0755 "$base/data/.minetest/games" "$base/data/.minetest/mods"

# Fetch a specific Minetest Game release state, independent of the engine tag.
game="$base/games/minetest"
git clone --no-checkout https://github.com/luanti-org/minetest_game.git "$game"
git -C "$game" rev-parse --show-toplevel
git -C "$game" checkout --detach "$game_commit"
test -s "$game/game.conf"

docker run -d --name "$name" \
  --restart unless-stopped \
  --publish 30000:30000/udp \
  --mount "type=bind,src=$base/config,dst=/etc/minetest,readonly" \
  --mount "type=bind,src=$base/data,dst=/var/lib/minetest" \
  --mount "type=bind,src=$base/games,dst=/var/lib/minetest/.minetest/games,readonly" \
  --mount "type=bind,src=$base/mods,dst=/var/lib/minetest/.minetest/mods,readonly" \
  "$image" --config /etc/minetest/minetest.conf --gameid minetest --worldname world
