# R6｜T16～T19 紀錄稽核

> 負責：R6 紀錄稽核工程師 ．區域：雪梨 `ap-southeast-2`．主機：`luanti-server`（`i-0e20a6ad26072e203`）

## 進度總覽（2026-12-24 14:30）

| 任務 | 狀態 | 備註 |
|---|---|---|
| T16 | ✅ 完成 | 伺服器 log 進 `luanti-server-log`，查得到玩家進出 |
| T17 | ✅ 完成 | `Luanti / PlayerJoins` 會隨玩家加入增加，已可給 R5 儀表板用 |
| T18 | ✅ 完成 | 告警演練約 2 分鐘觸發、查得到是誰；2026-12-22 14:25 全組收到 `luanti-alarms` 告警信 |
| T19 | ✅ 完成 | 查得到誰、幾點刪了備份桶的檔案；加碼建立備份刪除告警 `luanti-alarm-backup-delete` |

## 任務要求

| 任務 | 要做的事 | 驗收方式 |
|---|---|---|
| T16 | 用 agent 把伺服器 log 收進 CloudWatch Logs | Logs 看得到玩家進出紀錄 |
| T17 | 把「玩家加入」轉成指標 | 有人加入，指標數字就增加 |
| T18 | CloudTrail 送進 Logs，篩選安全群組變更並告警 | 改安全群組時告警會響，查得到是誰、幾點 |
| T19 | 開 S3 資料事件 | 查得出刪除者和時間 |

## 資源清單

| 資源 | 名稱 | 用途 |
|---|---|---|
| 日誌群組 | `luanti-server-log` | 遊戲伺服器 log（T16） |
| 指標 | `Luanti / PlayerJoins` | 玩家加入次數（T17，給 R5 儀表板） |
| 追蹤 | `luanti-trail` | CloudTrail 追蹤（T18、T19） |
| 日誌群組 | `luanti-cloudtrail-log` | CloudTrail 紀錄 |
| 指標 | `Audit / SecurityGroupChanges` | 安全群組變更次數（T18） |
| 告警 | `luanti-alarm-sg-change` | 安全群組被改就寄信（T18） |
| 指標 | `Audit / BackupDeletes` | 備份桶刪除次數（T19 加碼） |
| 告警 | `luanti-alarm-backup-delete` | 備份被刪就寄信（T19 加碼） |

## 需要其他角色配合

| 項目 | 負責 | 狀態 |
|---|---|---|
| `luanti-ec2-role` 加掛 `CloudWatchAgentServerPolicy` | R4 | ✅ |
| 備份桶名稱（T19 要用） | R4 | ✅ `luanti-world-backup-r4-20261222` |
| SNS 通知主題名稱（告警要用） | R5 | ✅ `luanti-alarms`（訂閱待 R5 處理） |
| agent 設定順序：R5 先 `fetch-config`，R6 再 `append-config` | R5、R6 | ✅ 兩份設定並存 |
| `luanti-alarms` Email 訂閱 | R5 | ✅ 全組 7 人已確認 |

---

## T16 伺服器 log 收進 CloudWatch Logs

Luanti 跑在 Docker 裡，log 走容器標準輸出（`docker logs`），Docker 會存成 `/var/lib/docker/containers/<容器ID>/<容器ID>-json.log`。agent 直接收這個檔，不用改 R2 的容器。

### 分工

| 誰 | 做什麼 |
|---|---|
| R4 | `luanti-ec2-role` 加掛 `CloudWatchAgentServerPolicy` ✅ |
| R5 | 安裝 agent，用 `fetch-config` 載入指標設定（記憶體、硬碟） |
| R6 | 在 R5 之後用 `append-config` 加上 log 設定 |

> ⚠️ 順序不能反：`fetch-config` 會把整份設定蓋掉。R5 之後如果重跑 `fetch-config`，R6 要再跑一次第 3 步。

### 第 0 步：先確認 R5 做完

問 R5：agent 裝好、`fetch-config` 跑完了嗎？之後若重跑 `fetch-config`，先通知 R6。

### 第 1 步：連進主機，確認 agent 在跑

EC2 → `luanti-server` → **連線** → **工作階段管理員** → **連線**

```bash
sudo bash
/opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a status
```

看到 `"status": "running"` 代表 R5 已裝好。

### 第 2 步：確認 log 檔位置

```bash
docker inspect luanti-server --format '{{.LogPath}}'
grep -c "joins game" $(docker inspect luanti-server --format '{{.LogPath}}')
```

- 第一行印出 `/var/lib/docker/containers/.../...-json.log`，就是 agent 要收的檔
- 第二行是 log 裡「玩家加入」的筆數，`0` 代表還沒人連過，不是錯誤
- 第一行出錯或空白：容器名稱不是 `luanti-server`，先跑 `docker ps` 查名稱

### 第 3 步：寫設定並附加

內容同 [`config/cloudwatch-agent-logs.json`](config/cloudwatch-agent-logs.json)，用 heredoc 直接建檔，不用開 `vi`：

```bash
cat > /opt/aws/amazon-cloudwatch-agent/etc/r6-logs.json <<'EOF'
{
  "logs": {
    "logs_collected": {
      "files": {
        "collect_list": [
          {
            "file_path": "/var/lib/docker/containers/*/*-json.log",
            "log_group_name": "luanti-server-log",
            "log_stream_name": "{instance_id}",
            "retention_in_days": 7
          }
        ]
      }
    }
  }
}
EOF
/opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a append-config -m ec2 -s -c file:/opt/aws/amazon-cloudwatch-agent/etc/r6-logs.json
/opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a status
```

### 第 4 步：驗收

1. 用 Luanti（5.18.1）連 `13.55.49.25:30000`（Elastic IP），進去後離開（自己連或請同學連都可以）
2. CloudWatch → 日誌群組 → `luanti-server-log` → 搜尋 `joins game`
3. 看得到紀錄即通過

### 結果

- agent 讀到兩份設定：`file_r5-host.json`（R5 指標）＋`file_r6-logs.json`（R6 log），並存不衝突
- agent 從檔案開頭讀起，連較早的紀錄也會送上來
- `file_path` 用萬用字元 `*`，R2 重建容器（容器 ID 改變）後，新容器的 log 檔一樣會被收；重建後到 `luanti-server-log` 確認有新的 `listening on [::]:30000` 紀錄即可
- 玩家紀錄格式（log 是 Docker JSON，Luanti 內容在 `"log"` 欄位）：
  - `ACTION[Server]: r6test [::ffff:<IP>] joins game. List of players: r6test`
  - `ACTION[Server]: r6test leaves game. List of players:`

截圖：`T16-01-agent-running.png`、`T16-02-log-path.png`、`T16-02-log-sample.png`、`T16-03-append-config.png`、`T16-03-append-config-result.png`、`T16-04-log-group.png`、`T16-05-joins-game.png`

## T17 玩家加入轉成指標

1. 日誌群組 `luanti-server-log` → **指標篩選條件** → **建立指標篩選條件**（名稱 `luanti-player-join-filter`）
2. 篩選模式：`"joins game"`（含雙引號），用現有紀錄測試，找得到筆數
3. 命名空間 `Luanti`、指標名稱 `PlayerJoins`、指標值 `1`、預設值 `0`
4. 建好後通知 R5 加進儀表板（T13）
5. 建好**之後**再連一次遊戲，指標數字增加即通過

結果：篩選器 `luanti-player-join-filter` → `Luanti / PlayerJoins`。2026-12-22 12:51 用 `r6test` 連線，圖上 04:51 UTC 出現 1。

> 看指標圖時：時間範圍選 **1 小時**以上、統計選**總和**、期間 **1 分鐘**。範圍太短（例如 1 分鐘）會因為指標延遲而顯示「無可用資料」。篩選器只算建立之後的新紀錄，不會回頭補算。

截圖：`T17-01-metric-filter.png`、`T17-02-metric-filter-created.png`、`T17-03-playerjoins-graph.png`

## T18 CloudTrail 送進 Logs，安全群組變更告警

### 建追蹤（主控台實測過的步驟）

> ⚠️ 不要用 CloudTrail「儀表板」上的建立按鈕，它會開「快速建立線索」，那個頁面**沒有 CloudWatch Logs 選項**。

1. CloudTrail → 按左上角側欄圖示打開選單 → **線索** → 右上角 **建立線索**
2. 確認左邊有「步驟 1～3」，才是完整流程

**步驟 1：選擇線索屬性**

| 欄位 | 填法 |
|---|---|
| 線索名稱 | `luanti-trail` |
| 為組織中的所有帳戶啟用 | 灰色不能勾，不用管 |
| 儲存位置 | 建立新的 S3 儲存貯體 |
| 線索日誌儲存貯體和資料夾 | 用預設名稱（`aws-cloudtrail-logs-<帳號ID>-<亂碼>`） |
| 日誌檔案 SSE-KMS 加密 | **取消勾選**（預設是勾的，勾著要多建 KMS 金鑰、多收費） |
| 日誌檔案驗證 | 維持預設勾選 |
| SNS 通知交付 | 不勾 |
| CloudWatch Logs | **勾「已啟用」** |
| 日誌群組 | 全新，名稱 `luanti-cloudtrail-log` |
| IAM 角色 | 全新，角色名稱 `luanti-cloudtrail-role` |
| 標籤 | 暖身標籤＋`Owner` = `R6` |

**步驟 2：選擇日誌事件**

- 事件類型只勾 **管理事件**；資料事件、Insights 事件、網路活動事件都不勾
- API 活動的**讀取**和**寫入**都勾，兩個「排除」不勾（管理事件第一個複本免費）
- 資料事件在這裡先不勾，T19 再回來編輯追蹤加上

**步驟 3：檢閱和建立** → 確認後按 **建立線索**

3. 建好後等幾分鐘，CloudWatch → 日誌群組 → `luanti-cloudtrail-log` 開始有紀錄

> 🔒 這幾頁的截圖都會出現 12 碼帳號 ID（儲存貯體名稱裡），上傳前要遮掉。

### 篩選器＋告警

1. 日誌群組 `luanti-cloudtrail-log` → **建立指標篩選條件**（名稱 `luanti-sg-change-filter`）
2. 篩選模式貼上 [`config/sg-change-metric-filter.txt`](config/sg-change-metric-filter.txt)
3. 命名空間 `Audit`、指標名稱 `SecurityGroupChanges`、值 `1`、預設值 `0`
4. 勾選篩選條件 → **建立警示**：統計**總和**、期間 **1 分鐘**、條件**大於等於 1**
5. 其他組態：資料點 1 出於 1、**缺少資料視為良好**
6. 通知：警示中 → `luanti-alarms`；警示名稱 `luanti-alarm-sg-change`，標籤 `Owner = R6`

### 驗收（自己演練一次）

> 不要動 R3 的遊戲安全群組 `luanti-game-sg`，改用自己建的測試安全群組，玩家不會斷線。

1. EC2 → 安全群組 → 建立安全群組：名稱 `luanti-r6-test-sg`，VPC 選 `vpc-068fe21c568dac22d`，不加任何規則，標籤 `Owner = R6`
2. 編輯傳入規則 → 新增一條（例如自訂 TCP 9999，來源選我的 IP）→ 儲存，再把這條刪掉 → 儲存
3. 約 5 分鐘內，`luanti-alarm-sg-change` 從「好」變成「警示中」（CloudTrail 送進 Logs 有延遲）
4. 用 [`config/logs-insights-queries.md`](config/logs-insights-queries.md) 的 Q2 查得到自己、時間、`groupId`
5. 刪掉 `luanti-r6-test-sg`

### 通知

告警一開始先建成「無動作」，R5 建好 `luanti-alarms` 後補上：CloudWatch → 警示 → `luanti-alarm-sg-change` → 動作 → 編輯 → 設定動作 → 新增通知 → 警示中 → `luanti-alarms`。

> ⚠️ 主題沒有已確認的訂閱，告警響了也寄不到任何人。訂閱的人要到信箱按「Confirm subscription」。

### 目前進度

- ✅ `luanti-trail` 已建立（雪梨，多區域，送進 `luanti-cloudtrail-log`，保留 1 週）
- ✅ `luanti-sg-change-filter` → `Audit / SecurityGroupChanges`
- ✅ `luanti-alarm-sg-change`（總和、1 分鐘、>= 1、遺失資料視為良好），狀態「好」
- ✅ 演練（2026-12-21 23:58～00:00）：用 `luanti-r6-test-sg` 加、刪規則，約 2 分鐘告警變「警示中」；Logs Insights 查到 `CreateSecurityGroup`、`AuthorizeSecurityGroupIngress`、`RevokeSecurityGroupIngress` 三筆，查得到是誰、幾點、哪個安全群組
- ✅ 已刪掉 `luanti-r6-test-sg`
- ✅ 通知：2026-12-22 已在 `luanti-alarm-sg-change` 加上「警示中 → `luanti-alarms`」
- ✅ 收信測試（2026-12-22 14:25）：全組 7 人訂閱確認後，用 `luanti-r6-test-sg` 再演練一次，收到 `ALARM: "luanti-alarm-sg-change" in Asia Pacific (Sydney)`（OK → ALARM，2 個資料點）

### 怎麼判斷「是誰」

`userIdentity.arn` 格式是 `arn:aws:sts::<帳號ID>:assumed-role/<角色名稱>/<工作階段名稱>`。

- 我們自己登入主控台：角色是 `AccountFullAccessRole`，工作階段名稱是一串 ID，不是人名
- 攻擊手切換事故角色進來：角色名稱會是**事故角色的名稱**，一眼就能分出是外部的人
- 角色名稱是 `CloudFormationRoleManager...`、`sourceIPAddress` 是 `cloudformation.amazonaws.com`：CloudFormation 自動建立或刪除安全群組，不是攻擊，但告警一樣會響

> ⚠️ 查詢不要預先排除 CloudFormation，否則會出現「有告警信、卻查不到是誰」的情況（2026-12-24 15:48、15:50 兩封告警即是如此）。先看全部紀錄再判斷，整理報告時才排除。查詢見 [`config/logs-insights-queries.md`](config/logs-insights-queries.md)。
- 搭配 `sourceIPAddress` 和時間一起回報

截圖：`evidence/T18-01` ～ `T18-23`

## T19 S3 資料事件（誰刪了備份）

只記錄備份桶的刪除動作，避免主機每次備份上傳都被記錄（吵又花錢）。

1. CloudTrail → `luanti-trail` → **資料事件** → **編輯** → 加入資料事件類型 **S3**
2. 用進階事件選擇器，條件照 [`config/s3-data-event-selector.json`](config/s3-data-event-selector.json)：
   - 資源類型 `AWS::S3::Object`
   - `resources.ARN` 開頭 `arn:aws:s3:::luanti-world-backup-r4-20261222/`（結尾的 `/` 不能漏）
   - `eventName` 等於 `DeleteObject`、`DeleteObjects`
   - 主控台「JSON 檢視」要跟 `config/s3-data-event-selector.json` 一模一樣
3. 驗收：在備份桶上傳 `r6-test/test.txt` 再刪掉，約 5 分鐘後用 Q3 查得到自己
   - ✅ 2026-12-22 09:37 演練：刪除 `r6-test/` 測試檔，Q3（時間範圍至少 1h）查到 `DeleteObjects` 與 `DeleteObject` 各 2 筆，查得到是誰、幾點、哪個桶
   - 從主控台刪一次檔會留兩種紀錄：`DeleteObjects`（批次請求，有 `bucketName`）和 `DeleteObject`（每個物件一筆）
   - ⚠️ Logs Insights 預設時間範圍可能只有 5 分鐘，查不到時先把範圍拉長

> ⚠️ 資料事件**不會**出現在 CloudTrail 的「事件歷史記錄」，只能到 `luanti-cloudtrail-log` 用 Logs Insights 查。

### 加碼：備份刪除告警（E4 用）

E4 原本沒有告警，只能等 R4 自己發現。T19 的資料事件已經送進 `luanti-cloudtrail-log`，照 T18 的做法加篩選條件和告警即可。

1. 日誌群組 `luanti-cloudtrail-log` → **建立指標篩選條件**（名稱 `luanti-backup-delete-filter`）
2. 篩選模式貼上 [`config/backup-delete-metric-filter.txt`](config/backup-delete-metric-filter.txt)；不用限定桶名，資料事件本來就只記錄備份桶
3. 命名空間 `Audit`（用現有的）、指標名稱 `BackupDeletes`、值 `1`、預設值 `0`
4. 勾選篩選條件 → **建立警示**：統計**總和**、期間 **1 分鐘**、條件**大於等於 1**
5. 其他組態：資料點 1 出於 1、**缺少資料視為良好**
6. 通知：警示中 → `luanti-alarms`；名稱 `luanti-alarm-backup-delete`；描述寫上「跑 Q3 查是誰、通知 R4 用版本控制救回」；標籤 `Owner = R6`

> ⚠️ 限制：資料事件送進 Logs 約 5 到 10 分鐘，比安全群組告警慢。R4 若用指令刪舊備份會誤報；用 S3 生命週期規則清檔則不會觸發（不算 API 刪除）。

截圖：`T19-01-data-event-selector.png`、`T19-02-data-event-json.png`、`T19-03-data-event-saved.png`、`T19-04-query-who-deleted.png`、`T19-05-backup-delete-filter-pattern.png` ～ `T19-10-backup-alarm-name.png`

---

## 收尾（下課前）

先問 R1 哪些要保留（事後報告可能還要用紀錄），再處理：

- [ ] 關掉 `luanti-trail` 的 S3 資料事件，或停止記錄這個追蹤
- [ ] CloudTrail 自動建的 S3 桶 `aws-cloudtrail-logs-...` 不會跟著追蹤刪掉：要刪的話先清空再刪
- [ ] 日誌群組 `luanti-server-log`、`luanti-cloudtrail-log` 保留 1 週會自動清，不用手動刪
- [ ] 確認截圖已遮掉帳號 ID、IP、Email
- [x] 測試安全群組 `luanti-r6-test-sg` 已刪除

## 驗收結果

- ✅ T16 log 收進 `luanti-server-log`（2026-12-22 11:56 用 `r6test` 連線驗證，查得到 joins / leaves game）
- ✅ T17 `PlayerJoins` 指標會增加（2026-12-22 12:51 連線後，指標在 04:51 UTC 出現 1）
- ✅ T18 改安全群組會告警、寄信給全組、查得到是誰
- ✅ T19 查得到刪除者與時間
- ✅ 加碼：備份刪除告警 `luanti-alarm-backup-delete` 已建立
