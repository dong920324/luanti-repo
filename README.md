# luanti-repo — Luanti 遊戲伺服器 AWS 維運賽

本倉庫是 **luanti-game** 專案的團隊協作中心：分工、進度追蹤、演練紀錄與事後報告都放這裡。

| 項目 | 內容 |
|---|---|
| AWS 專案名稱 | `luanti-game` |
| AWS 區域 | `ap-southeast-2`（雪梨） |
| 遊戲伺服器 | Luanti 5.18.1（Docker），Minetest Game |
| 值班指揮（組長） | R1 |

---

## 📅 團隊開會時段

| 星期 | 時間 |
|---|---|
| 週二 | 10:00 – 14:30 |
| 週三 | 10:30 – 11:30 |

> 有阻塞或需要跨角色協助，請在 Issue 標註負責角色（例：`R3`）並在開會時段提出。

---

## 👥 組別分工

| 角色 | 職責 | 負責任務 |
|---|---|---|
| R1 值班指揮（組長） | 開服、預算、事故指揮、玩家公告、事後報告、進度協調 | T01、T22、T24、T25 |
| R2 主機工程師 | Elastic IP、User Data、開機自動上線、加密硬碟、資源標籤 | T02～T05 |
| R3 網路工程師 | 安全群組規則、網路防護、封鎖攻擊 IP | T06、T20、T21 |
| R4 儲存與備份工程師 | S3 備份與還原 | T07～T11 |
| R5 監控工程師 | CloudWatch 監控與告警 | T12～T15 |
| R6 紀錄稽核工程師 | CloudTrail / 日誌稽核 | T16～T19 |
| R7 攻擊手（紅隊） | 故障演練攻擊 | T23 |

> ⚠️ **各角色只改自己負責的 AWS 資源**。要改別人負責的設定，請先開 Issue 或在群組 @ 對方。

---

## 🗂️ 任務對照與進度追蹤

狀態：⬜ 未開始　🟨 進行中　✅ 完成（附截圖後才算完成）

| 任務 | 階段 | 內容 | 負責 | 狀態 | 證據 / 備註 |
|---|---|---|---|---|---|
| T01 | 開服準備 | EC2＋Docker 跑 Luanti，客戶端可連線 | R1 | ✅ | 12/22 客戶端連線成功，2 人在線：[截圖](docs/evidence/T01-13-in-world.png) |
| T02 | 開服準備 | 固定 IP（Elastic IP） | R2 | ✅ | [彈性 IP](r2-host/T02-彈性IP.md) |
| T03 | 開服準備 | 存檔放 gp3 加密硬碟 | R2 | ✅ | [EBS 硬碟加密](r2-host/T03-EBS硬碟加密.md) |
| T04 | 開服準備 | User Data / 開機自動上線 | R2 | ✅ | [開機自動上線](r2-host/T04-開機自動上線.md) |
| T05 | 開服準備 | 資源標籤 | R2 | ✅ | [資源標籤](r2-host/T05-資源標籤.md)：用 `Project = luanti-game` 可篩出 EC2、EBS、S3；老師的指定標籤名稱仍待確認 |
| T06 | 開服準備 | 安全群組規則 | R3 | ✅ | [R3-T06](r3-network/T06-安全群組與SessionManager.md) |
| T07 | 備份 | IAM 最小權限與臨時憑證 | R4 | ✅ | [IAM 權限](r4-backup/T07-IAM.md)：主機只能寫入備份資料夾，越權寫入與讀取都被拒絕 |
| T08 | 備份 | S3 世界備份＋版本控制 | R4 | ✅ | [S3 世界備份](r4-backup/T08-S3-backup.md)：每 5 分鐘自動備份 |
| T09 | 備份 | EBS 自動快照 | R4 | ✅ | [EBS 快照](r4-backup/T09-EBS-snapshot.md)：每日一次、保留 7 份，首份已完成 |
| T10 | 備份 | S3 遠端媒體 | R4 | ✅ | [遠端媒體](r4-backup/T10-remote-media.md)、[R2 主機端紀錄](r2-host/T10-輔助R4-遠端媒體設定.md) |
| T11 | 備份 | S3 生命週期分層 | R4 | ✅ | [生命週期](r4-backup/T11-lifecycle.md)：30 天後轉 Standard-IA |
| T12～T15 | 監控 | CloudWatch 監控告警 | R5 | 🟨 | [R5 說明](monitoring/README.md)、[截圖](monitoring/screenshots/README.md)：監控、Dashboard、告警已部署且狀態正常，全組 Email 已訂閱；待停機與記憶體演練驗收 |
| T16～T19 | 稽核 | CloudTrail / 日誌稽核 | R6 | ✅ | [R6 說明與截圖](r6-audit/README.md)；12/22 14:25 告警收信測試成功 |
| T20～T21 | 網路防護 | 網路防護、封鎖攻擊 IP | R3 | ✅ | [T20](r3-network/T20-FlowLogs與E6查詢.md)、[T21](r3-network/T21-NACL封鎖演練.md) |
| T22 | 月底結算 | AWS Budgets 預算告警 | R1 | ✅ | [預算](docs/evidence/T22-01-budget-list.png)、[設定](docs/evidence/T22-02-budget-details.png)、[告警門檻](docs/evidence/T22-03-alert-thresholds.png) |
| T23 | 開服準備 | 開 4 台 `t3.micro` 給四組攻擊手登入，套用老師給的權限 | R7 | ⬜ | 老師 12/23 更新做法：權限上課時才給；四組攻擊手各交一把公鑰，守方用範本一組建一台 |
| T24 | 月底結算 | 事後報告 | R1 | 🟨 | [被攻擊前摘要](docs/T24-被攻擊前摘要.md)、[演練報告](docs/T24-演練報告.md)（每人寫自己那段）、[現場紀錄表](docs/T24-事後報告與演練時間線.md) |
| T25 | 開服營運 | 玩家狀態公告 | R1 | 🟨 | 12/22 兩次維護的公告已發布（恢復公告 13:11、15:59）；演練時續用[範本](docs/T25-玩家狀態公告範本.md) |

> 各角色完成任務時，請直接改這張表的「狀態」與「證據」欄並送 PR（或請 R1 更新）。

---

## 🏗️ 架構圖

![Luanti 遊戲伺服器 AWS 架構圖](docs/架構圖.png)

> 12/24 被攻擊前的狀態。要修改請改 [SVG 原檔](docs/架構圖.svg)。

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
| 公網 IP | Elastic IP `13.55.*.*`（完整位址請看群組公告或 AWS 主控台） |
| IAM Role | `luanti-ec2-role`（`AmazonSSMManagedInstanceCore`、`luanti-s3-backup-policy`、`CloudWatchAgentServerPolicy`） |
| 管理連線 | SSM Session Manager（**未開 SSH 22**） |
| 安全群組 | `luanti-game-sg`（傳入只開 UDP 30000，由 R3 管理） |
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
2. 「加入遊戲」→ 位址填 Elastic IP（看群組公告）→ 連接埠 `30000`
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
├── docs/                              # R1 文件與截圖
│   ├── 架構圖.png、架構圖.svg         # AWS 架構圖
│   ├── T24-被攻擊前摘要.md            # 演練前盤點
│   ├── T24-演練報告.md                # 全組一份，每人寫自己那段
│   ├── T24-事後報告與演練時間線.md     # 演練快速紀錄表＋事後報告範本
│   ├── T25-玩家狀態公告範本.md         # 開服 / 搶修 / 恢復公告範本
│   └── evidence/                      # R1 驗收截圖（T01、T22）
├── monitoring/                        # R5：T12～T15
├── r2-host/                           # R2：T02～T05、輔助 T10、伺服器設定檔
├── r3-network/                        # R3：T06、T20、T21、E3/E6 手冊
├── r4-backup/                         # R4：T07～T11、E4/E5 復原方案
└── r6-audit/                          # R6：T16～T19
```

> 🔒 本倉庫為 **Public**：請勿上傳 AWS Access Key、密碼、帳號 ID、帳單明細等敏感資訊；截圖上傳前請遮蔽帳號 ID 與 Email。
