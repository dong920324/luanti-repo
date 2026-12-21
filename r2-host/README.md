---
author: 24in
---

# R2｜Luanti 主機驗收

[查看 T02～T05 驗收回報與截圖](evidence/README.md) · [小組進度表](../README.md)

## 既有主機檢查

在小組允許的時段，透過 EC2 的 Session Manager 進入主機。只需確認既有服務，不用重新部署容器。若主機上已有這份 repo，可在 repo 根目錄執行唯讀檢查。

```bash
sudo bash r2-host/check.sh
```

[check.sh](check.sh) 檢查 Docker 開機設定、容器狀態、重啟策略、UDP 30000、資料掛載及世界識別。這支腳本不會自動開機、改動容器或寫入存檔。

若主機上沒有 repo，也可以直接逐項查詢。

```bash
sudo systemctl is-enabled docker
sudo docker inspect -f '{{.HostConfig.RestartPolicy.Name}} {{.State.Status}}' luanti-server
sudo docker port luanti-server 30000/udp
sudo docker exec luanti-server luantiserver --version
sudo docker inspect -f '{{range .Mounts}}{{println .Source "->" .Destination .RW}}{{end}}' luanti-server
```

主機使用的 `unless-stopped` 會保留手動停止狀態。重做停機測試時，先和 R1 約定時段並確認 R4 的備份安排，保持容器運行，直接對 EC2 做 Stop → Start。請玩家在管理員手動介入前，用原位址重新連線。

## 交接

- **R4**　世界存檔目錄為 `/opt/luanti/data/.minetest/worlds/world`。建立 S3 儲存貯體後與 R2 核對 `Project=luanti-game` 標籤。
- **R5、R6**　容器為 `luanti-server`，資料目錄為 `/opt/luanti/data`。監控指標與登入紀錄由負責人依實測核對。
