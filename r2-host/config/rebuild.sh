#!/bin/bash
# 24in
# 在新的 Amazon Linux 2023 主機重建 Luanti 伺服器，用 sudo bash rebuild.sh 執行
# 會產生全新的世界；要接續存檔，先在第 5 步之前還原備份
set -euo pipefail

# 1. 安裝 Docker 和 Git，並設成開機啟動
dnf install -y docker git
systemctl enable --now docker

# 2. 建四個資料夾，data 給容器的使用者寫入（.minetest 要先建好，否則會變成 root 的）
mkdir -p /opt/luanti/{config,data/.minetest,games,mods}
chown -R 30000:30000 /opt/luanti/data

# 3. 下載遊戲，切到現在用的版本
git clone https://github.com/luanti-org/minetest_game.git /opt/luanti/games/minetest_game
git -C /opt/luanti/games/minetest_game checkout 9e895af6e9feb98332fa1a778001442f5669bc20

# 4. 放設定檔
curl -fsSL -o /opt/luanti/config/minetest.conf https://raw.githubusercontent.com/dong920324/luanti-repo/main/r2-host/config/minetest.conf

# 5. 啟動容器
docker run -d \
  --name luanti-server \
  --restart unless-stopped \
  --user minetest:minetest \
  -p 30000:30000/udp \
  -p 127.0.0.1:30000:30000/tcp \
  -v /opt/luanti/data:/var/lib/minetest \
  -v /opt/luanti/config:/etc/minetest:ro \
  -v /opt/luanti/games:/var/lib/minetest/.minetest/games:ro \
  -v /opt/luanti/mods:/var/lib/minetest/.minetest/mods:ro \
  ghcr.io/luanti-org/luanti:5.18.1 \
  --config /etc/minetest/minetest.conf \
  --gameid minetest_game \
  --worldname world
