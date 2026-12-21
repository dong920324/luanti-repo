# luanti-repo — Luanti 遊戲伺服器 AWS 維運賽

本倉庫是 **luanti-game** 專案的團隊協作中心：分工、進度追蹤、演練紀錄與事後報告都放這裡。

| 項目 | 內容 |
|---|---|
| AWS 專案名稱 | `luanti-game` |
| AWS 區域 | `ap-southeast-2`（雪梨） |
| 遊戲伺服器 | Luanti 5.18.1（Docker），Minetest Game |
| 值班指揮（組長） | R1 10_蒲智東 |

---

## 📅 團隊開會時段

| 星期 | 時間 |
|---|---|
| 週二 | 10:00 – 14:30 |
| 週三 | 10:30 – 11:30 |

> 有阻塞或需要跨角色協助，請在 Issue 標註負責角色（例：`R3`）並在開會時段提出。

---

## 👥 組別分工

| 角色 | 成員 | 職責 | 負責任務 |
|---|---|---|---|
| R1 值班指揮（組長） | 10_蒲智東 | 開服、預算、事故指揮、玩家公告、事後報告、進度協調 | T01、T22、T24、T25 |
| R2 主機工程師 | 23_杜潼 | Elastic IP、User Data、開機自動上線、加密硬碟、資源標籤 | T02～T05 |
| R3 網路工程師 | 03_駱佳妘 | 安全群組規則、網路防護、封鎖攻擊 IP | T06、T20、T21 |
| R4 儲存與備份工程師 | 20_陳彥茹 | S3 備份與還原 | T07～T11 |
| R5 監控工程師 | 15_徐子軒 | CloudWatch 監控與告警 | T12～T15 |
| R6 紀錄稽核工程師 | 04_李冠融 | CloudTrail / 日誌稽核 | T16～T19 |
| R7 攻擊手（紅隊） | 06_徐瑞佑 | 故障演練攻擊 | T23 |

> ⚠️ **各角色只改自己負責的 AWS 資源**。要改別人負責的設定，請先開 Issue 或在群組 @ 對方。

---

## 🗂️ 任務對照與進度追蹤

狀態：⬜ 未開始　🟨 進行中　✅ 完成（附截圖後才算完成）

| 任務 | 階段 | 內容 | 負責 | 狀態 | 證據 / 備註 |
|---|---|---|---|---|---|
| T01 | 開服準備 | EC2＋Docker 跑 Luanti，客戶端可連線 | R1 | 🟨 | 已部署；待 T06 開埠＋客戶端連線驗收 |
| T02 | 開服準備 | 固定 IP（Elastic IP） | R2 | ✅ | EC2 停機再開後，玩家以原 IP 重新連線成功。[位址綁定截圖](r2-host/evidence/T02-01-elastic-ip.png) |
| T03 | 開服準備 | User Data / 開機自動上線 | R2 | ✅ | Docker 已啟用，容器採用 `unless-stopped`。R2 確認重新開機後無須手動啟動容器。[檢查截圖](r2-host/evidence/T03-01-auto-start.png) |
| T04 | 開服準備 | 加密硬碟 | R2 | ✅ | 20 GiB gp3 已加密，容器資料掛載至 `/opt/luanti/data`。[磁碟與掛載截圖](r2-host/evidence/T04-01-ebs-encryption.png) |
| T05 | 開服準備 | 資源標籤 | R2 | ⬜ | 未完成。EC2、EBS 已設定 `Name` 和 `Project=luanti-game`，等待 R4 建立 S3 儲存貯體後補齊標籤。[標籤截圖](r2-host/evidence/T05-01-resource-tags.png) |
| T06 | 開服準備 | 安全群組規則 | R3 | ⬜ | |
| T07～T11 | 備份 | S3 備份與還原 | R4 | ⬜ | |
| T12～T15 | 監控 | CloudWatch 監控告警 | R5 | ⬜ | |
| T16～T19 | 稽核 | CloudTrail / 日誌稽核 | R6 | ⬜ | |
| T20～T21 | 網路防護 | 網路防護、封鎖攻擊 IP | R3 | ⬜ | |
| T22 | 月底結算 | AWS Budgets 預算告警 | R1 | 🟨 | 已建立；待補截圖 |
| T23 | 故障演練 | 演練攻擊 | R7 | ⬜ | |
| T24 | 月底結算 | 事後報告 | R1 | 🟨 | 範本：[docs/T24-事後報告與演練時間線.md](docs/T24-事後報告與演練時間線.md) |
| T25 | 開服營運 | 玩家狀態公告 | R1 | 🟨 | 範本：[docs/T25-玩家狀態公告範本.md](docs/T25-玩家狀態公告範本.md) |

> 各角色完成任務時，請直接改這張表的「狀態」與「證據」欄並送 PR（或請 R1 更新）。

---

## 🖥️ EC2 伺服器基本資訊

| 項目 | 值 |
|---|---|
| 名稱 | `luanti-server` |
| Instance ID | `i-0e20a6ad26072e203` |
| AMI / 規格 | Amazon Linux 2023、`t3.micro` |
| 硬碟 | 20 GiB EBS `gp3`（已加密） |
| VPC | `vpc-068fe21c568dac22d` |
| 私網 IP | `172.31.47.214` |
| 公網 IP | `13.55.*.*`（已綁定固定 IP）。完整位址請至 EC2 → 執行個體 → `luanti-server` →「彈性 IP」欄查詢。 |
| IAM Role | `luanti-ec2-role`（`AmazonSSMManagedInstanceCore`） |
| 管理連線 | SSM Session Manager（**未開 SSH 22**） |
| 安全群組 | `luanti-sg`（傳入規則由 R3 設定，T06） |
| 平時狀態 | 不演練時 Stop 省費，開機前請在群組告知 |

### Docker / Luanti

| 項目 | 值 |
|---|---|
| 映像檔 | `ghcr.io/luanti-org/luanti:latest`（實測 5.18.1） |
| 容器名稱 | `luanti-server`（`--restart unless-stopped`） |
| 連接埠 | `30000/udp` |
| 遊戲 | `minetest_game`（`gameid="minetest"`） |
| 主機目錄 | `/opt/luanti/{config,data/.minetest,games,mods}` |
| 世界存檔 | `/opt/luanti/data/.minetest/worlds/world`（R4 備份對象） |

### 常用檢查指令（透過 SSM 連進主機後）

```bash
sudo docker ps --filter name=luanti-server     # 容器是否在跑
sudo docker logs --tail 50 luanti-server       # 看 log，應有 "listening on [::]:30000"
sudo docker restart luanti-server              # 重啟容器
ls -la /opt/luanti/data/.minetest/worlds/world # 確認世界存檔存在
```

### 玩家連線方式

1. 安裝 Luanti 5.18.x 客戶端：<https://www.luanti.org/downloads/>
2. 「加入遊戲」→ 位址填組內公告的 Elastic IP → 連接埠 `30000`
3. 自訂名稱與密碼 → 連線

---

## 🚨 事故處理流程（演練 E1～E6）

1. **發現**：告警（R5）或玩家回報 → 通知 R1
2. **派工**：R1 依症狀指派負責角色（對照表見 T24 文件）
3. **公告**：R1 在 5 分鐘內發搶修公告（T25），時間記入計分表備註
4. **修復**：負責角色處理，R6 協助查 CloudTrail 找原因
5. **恢復**：客戶端驗證可連線 → R1 發恢復公告
6. **復盤**：R1 於 24 小時內完成事後報告（T24）

---

## 📁 倉庫結構

```
.
├── README.md                          # 本文件：分工、進度、伺服器資訊
└── docs/
    ├── T24-事後報告與演練時間線.md     # 演練快速紀錄表＋事後報告範本
    └── T25-玩家狀態公告範本.md         # 開服 / 搶修 / 恢復公告範本
```

> 🔒 本倉庫為 **Public**：請勿上傳 AWS Access Key、密碼、帳號 ID、帳單明細等敏感資訊；截圖上傳前請遮蔽帳號 ID 與 Email。

<!-- 24in -->
