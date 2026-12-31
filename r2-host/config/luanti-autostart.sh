#!/bin/bash
# 24in
# 由 luanti-autostart.timer 每分鐘執行一次：luanti-server（或 Docker）停了就啟動它
# 不建立容器、不動存檔、不碰 luanti-server-old
# 暫停：sudo touch /etc/luanti-autostart.pause    恢復：sudo rm /etc/luanti-autostart.pause
# 紀錄：journalctl -u luanti-autostart.service（遊戲正常時不留訊息）
set -uo pipefail

NAME=luanti-server
WORLD=/opt/luanti/data/.minetest/worlds/world
PAUSE=/etc/luanti-autostart.pause
# R4 的兩支還原腳本執行期間會鎖住這兩個檔案
R4_LOCKS="/run/lock/luanti-r4-restore.lock /opt/luanti/restore-e5/lock"

log() { echo "[luanti-autostart] $*"; }

# 1. 遊戲在執行就結束；容器停了、或整個 Docker 被停，才往下走
if systemctl is-active --quiet docker; then
  docker_up=yes
  state=$(docker container inspect -f '{{.State.Status}}' "$NAME" 2>/dev/null) || {
    log "SKIP container $NAME not found"
    exit 0
  }
  case "$state" in
    exited|created) ;;
    running|restarting) exit 0 ;;
    *) log "SKIP container state is $state"; exit 0 ;;
  esac
else
  docker_up=no
  # 剛開機的 3 分鐘內由開機腳本負責啟動 Docker，不跟它搶
  if [ "$(cut -d. -f1 /proc/uptime)" -lt 180 ]; then
    log "SKIP host just booted, boot script starts docker"
    exit 0
  fi
fi

# 2. 暫停開關
if [ -e "$PAUSE" ]; then
  log "SKIP paused by $PAUSE"
  exit 0
fi

# 3. R4 正在還原就不動；沒有還原就握住鎖到啟動完成，避免還原在這時開始
for f in $R4_LOCKS; do
  [ -e "$f" ] || continue
  exec {fd}<"$f" || { log "SKIP cannot open $f"; exit 0; }
  flock -n "$fd" || { log "SKIP R4 restore is running ($f)"; exit 0; }
done

# 4. 存檔四個檔案都在、而且不是空檔，才啟動（和開機腳本相同）
for f in world.mt map.sqlite players.sqlite auth.sqlite; do
  if [ ! -s "$WORLD/$f" ]; then
    log "SKIP world file missing: $f, ask R4 to restore"
    exit 0
  fi
done

# 5. Docker 被停就先啟動 Docker
if [ "$docker_up" = no ]; then
  log "docker is not running, starting"
  systemctl start docker || { log "FAILED to start docker"; exit 1; }
fi

# 6. 再看一次容器，還是停止才啟動
state=$(docker container inspect -f '{{.State.Status}}' "$NAME") || exit 1
case "$state" in exited|created) ;; *) exit 0 ;; esac
log "container is $state, starting"
if docker start "$NAME" >/dev/null; then
  log "STARTED $NAME"
else
  log "FAILED to start $NAME"
  exit 1
fi
