---
author: 24in
---

# R2｜Luanti 主機部署與驗收

**小組現有主機先看第 1 節。** R1 已在小組 README 記錄既有主機和世界。請先保留現況。第 2 節只用於獲准新建的空白主機，不能拿來修復舊主機。

小組採用雪梨區域 `ap-southeast-2`、容器 `luanti-server`、Minetest Game 和世界 `world`。本文描述操作方法，實際狀態以主控台和玩家測試為準。

## 1. 為什麼 User Data 空白也能開服？

User Data 是建立 EC2 時可以提供的初始化腳本。欄位空白無法證明最初怎麼安裝。管理者可以透過 Session Manager 手動部署，也可能從預先安裝好軟體的映像啟動。第一次安裝和每次重開機是兩件事。

| 要查的事 | 看哪裡 |
|---|---|
| 伺服器程式從哪來 | Docker 設定中的 `ghcr.io/luanti-org/luanti` 是官方映像檔來源。它和小組的 Git 儲存庫分開管理。 |
| 開機後為何恢復 | Docker 服務隨系統啟動，`unless-stopped` 使原本在運行的容器恢復。曾手動停止的容器會保持停止。 |
| 有沒有下載小組腳本 | 核對部署紀錄、主機上的 Git 工作目錄及啟動服務。即使有本機副本，也不能由此判定每次開機都會更新。 |

### 既有主機的唯讀檢查

在取得組內授權後，從 EC2 選正確的主機，進入 Connect → Session Manager。若主機已停止，先和 R1 約時間，啟動會計費。這些指令不會安裝或重建容器。

```bash
sudo systemctl is-enabled docker
sudo systemctl is-active docker
sudo docker inspect -f '{{.Config.Image}} {{.HostConfig.RestartPolicy.Name}} {{.State.Status}}' luanti-server
sudo docker inspect -f '{{range .Mounts}}{{println .Source "->" .Destination .RW}}{{end}}' luanti-server
sudo docker port luanti-server 30000/udp
sudo docker logs --tail 50 luanti-server
```

確認 `data` 目錄可寫、遊戲埠使用 UDP、日誌顯示 `gameid="minetest"` 且正在監聽。若原有映像標籤是 `latest`，標籤本身無法證明實際版本。可在執行中的官方容器查詢版本，毋須拉取新映像。

```bash
sudo docker exec luanti-server luantiserver --version
```

如需了解首次安裝，先查 R1 的操作紀錄，再在主機私下查看 `/var/log/cloud-init-output.log`。日誌不完整時保留不確定性。不要把完整日誌、環境變數或含敏感資料的截圖上傳到公開 repo。

若主機上已有經確認的小組 repo，可以從 repo 根目錄執行 `sudo bash r2-host/check.sh`。它只查看本機 Docker、埠、資料掛載和 `world.mt`，不呼叫 AWS API。成功訊息不代表外部玩家一定能登入。

## 2. 新主機才使用的 User Data

### 事前條件

- 先獲得小組開機與費用同意，核對指定範本、機型和 Amazon Linux 2023。已有 User Data 時，先和範本負責人確認整合方式。
- 本範例使用加密 gp3 系統碟上的 `/opt/luanti`。若改用獨立資料碟，先規劃掛載順序與失敗保護，避免錯建空世界。
- 與 R3 確認主機首次開機就能存取系統套件、GitHub、GHCR 和 SSM。玩家入口為 UDP 30000，管理走 Session Manager，不開 SSH。與 R4 確認執行個體角色和備份安排。
- 此分支及指定 commit 必須能匿名讀取。GitHub 未推送的本機變更無法從 EC2 取得。若分支將改名或移除，先更新腳本並重新測試。

### 操作順序

1. 在此分支開啟 [config/user-data.sh](config/user-data.sh)，核對內容後複製完整純文字，第一行必須為 `#!/bin/bash`。
2. 建立新 EC2 時，在 Advanced details → User data 貼上腳本。不要勾選資料已經以 Base64 編碼。覆核資源和費用後再啟動。
3. 首次啟動會安裝 Docker 與 Git，從小組分支取回固定的部署 commit，啟用 Docker，執行 [config/start.sh](config/start.sh)。
4. 啟動腳本拉取官方 `ghcr.io/luanti-org/luanti:5.18.1`，從 [Minetest Game](https://github.com/luanti-org/minetest_game) 取得固定的遊戲版本，載入 [minetest.conf](config/minetest.conf)，以 `--gameid minetest --worldname world` 開服。設定不向公開清單宣告，存取範圍仍由安全群組等設定控制。
5. 世界建立後自動執行 [check.sh](check.sh)。在 Session Manager 依序查看下列結果，再做真人連線驗收。

```bash
sudo cloud-init status --long
sudo tail -n 80 /var/log/cloud-init-output.log
sudo bash /opt/luanti-repo/r2-host/check.sh
```

正常的停機再開流程不必重新 clone、pull 或執行 User Data。部署 commit 已固定，後續調整 `start.sh`、`minetest.conf` 或 `check.sh` 時，先提交、測試，再將 `user-data.sh` 的 `revision` 更新至該版。更新 GitHub 不會改動現有 EC2。

**遇到錯誤**　腳本遇到已存在的主機資料、同名容器或不完整下載會停止。先保留現場，核對雲端初始化日誌、磁碟掛載和容器日誌。若首次產生世界超過一分鐘，稍後可單獨重跑唯讀檢查。不要為了重試就清除目錄、移除容器或重建機器。

## 3. 存檔與交接

| 主機路徑 | 用途 |
|---|---|
| `/opt/luanti/config` | 容器唯讀設定 |
| `/opt/luanti/games/minetest` | 固定版本的遊戲內容 |
| `/opt/luanti/mods` | 預留唯讀模組目錄，初始為空 |
| `/opt/luanti/data/.minetest/worlds/world` | R4 備份的世界。還原前先協調停服，避免同時寫入 |

R5 需要容器名稱、實際掛載位置和監控指標。R6 需要實測的玩家加入日誌。監控端點與日誌採集請和各負責人確認，本腳本僅發布遊戲 UDP 埠。

## 4. R2 驗收清單

課堂任務表把硬碟列為 T03、自動上線列為 T04。小組 README 的 T03 和 T04 順序相反，交接時請一併寫出項目名稱。

- [ ] **T02 固定 IP**　確認 EIP 關聯正確。與 R1 約定停機時段，請玩家收藏位址，並在世界裡留一個可辨識的建築。
- [ ] **機型與加密硬碟**　用 `findmnt -T /opt/luanti/data` 對照 EC2 的 Storage 和實際 EBS。確認機型符合清單、磁碟類型 gp3、Encrypted 已啟用。
- [ ] **開機自動上線**　先確認容器正在運行且 R4 已備份。對同一台 EC2 做 Stop → Start。不要先手動停止容器。請同學在管理員登入前用原收藏連入，核對建築仍在。記下恢復時間。
- [ ] **T05 資源標籤**　依老師指定的鍵值核對 EC2、EBS，與 R4 確認 S3 可依相同標籤查找。依小組規定遮蔽截圖後再提交證據。
- [ ] **下課**　與 R1 確認關機，盤點保留的 EIP、EBS 和備份費用。釋放位址或刪除資料前先取得同意。

[官方 Docker 部署說明](https://docs.luanti.org/for-server-hosts/setup/containers/) · [Docker 重啟規則](https://docs.docker.com/engine/containers/start-containers-automatically/) · [EC2 User Data](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/user-data.html)
