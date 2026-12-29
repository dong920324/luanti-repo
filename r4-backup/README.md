# R4 儲存與備份工程師｜Luanti 遊戲伺服器 AWS 維運實作報告

專案：luanti-game ｜ 角色：R4 ｜ 任務：T07～T11 ｜ 實作日期：2026-12-22（台北時間，UTC+8）

> 本報告彙整實機操作、架構設計、驗收及維運交接，供團隊 PR 審查。依課程任務要求及實作證據，T07～T11 已全數符合本次功能驗收條件（5/5）。正式 E4／E5 事故復原演練與後續長期維運觀察另行追蹤，並非 T09、T11 的課程驗收缺項。資源 ID、私人 bucket 名稱、IP 及個人資訊已遮蔽或以占位符表示；設定範本不可未經核對直接部署。

## 1. 任務目的

Luanti 遊戲伺服器的地圖、玩家及帳號等資料會隨遊戲持續更新。主機磁碟損毀、誤刪資料或維護失敗，都可能使玩家進度遺失。因此 R4 負責建立應用資料層與磁碟層備份、權限隔離及儲存成本分層，將公開遊戲媒體與私人世界存檔分開。

| 任務 | 要解決的問題 | Solution（解決方案） |
|---|---|---|
| [T07 IAM 權限](T07-IAM.md) | 避免備份依賴長期 Access Key 或過廣 S3 權限 | EC2 IAM Role、限定 backups/ 寫入政策 |
| [T08 S3 世界備份](T08-S3-backup.md) | 世界資料或備份物件毀損、誤刪 | SQLite online backup、tar.gz、systemd 每 5 分鐘備份、S3 Versioning |
| [T09 EBS 自動快照](T09-EBS-snapshot.md) | 磁碟故障或需重建磁碟 | DLM 每日建立加密快照、保留最近 7 份 |
| [T10 S3 遠端媒體](T10-remote-media.md) | 首次登入下載遊戲媒體造成主機傳輸負擔 | 獨立媒體 bucket 經 HTTPS 公開唯讀、客戶端 fallback |
| [T11 S3 生命週期](T11-lifecycle.md) | 舊備份累積、存取頻率降低 | 合格的備份目前版本 30 日後轉 Standard-IA |

驗收依實機 CLI、AWS Console 及客戶端測試。T07～T11 的課程驗收條件已符合；正式復原演練與後續輪替、費用等維運觀察另外列示。

## 2. 核心觀念

| 觀念 | 原理 | 專案中的應用 |
|---|---|---|
| IAM Role / Instance Profile | EC2 以角色取得臨時憑證 | 不必在備份腳本保存 IAM User 長期金鑰 |
| Least Privilege（最小權限） | 授予必要 action 與 resource | 常態備份限指定前綴及上傳動作；復原另行授權 |
| S3 Bucket / Object / Prefix | 依 object key 保存物件，prefix 可組織並限定規則 | backups/ 保存壓縮檔；media/ 提供媒體 |
| S3 Versioning / Delete Marker | 物件版本保留；一般刪除可產生刪除標記 | 復原被誤刪或覆寫的有效版本 |
| SQLite Online Backup | 透過資料庫 API 複製使用中的資料庫 | 降低直接複製正在寫入的 SQLite 檔案所造成的一致性風險 |
| EBS Snapshot / DLM | 保存磁碟資料快照；DLM 自動排程及輪替 | 磁碟層的第二道備份 |
| Remote Media | 客戶端先依遠端媒體位置下載，未取得檔案再向遊戲主機請求 | 分擔媒體傳輸工作 |
| S3 Lifecycle / Standard-IA | 依條件轉換儲存類別或執行到期動作 | 保存較舊低頻存取的備份；本案沒有配置刪除 |

RPO（Recovery Point Objective）是可接受的資料回退時間，RTO（Recovery Time Objective）是預期恢復服務所需的時間。排程頻率是 RPO 的設計基礎，只有備份成功且可復原時才可能達成；實際 RPO、RTO 須由正式演練量測。

## 3. 架構設計

### 3.1 AWS 架構與資料流

```mermaid
flowchart LR
    C["Luanti 客戶端"]
    M["S3 媒體 bucket<br/>media/ HTTPS 公開唯讀"]
    subgraph EC["EC2 · Luanti 主機"]
        L["Docker luanti-server"]
        W["EBS 20 GiB<br/>世界與主機資料"]
        T["systemd timer<br/>每 5 分鐘"]
        B["備份 service<br/>SQLite backup + tar.gz"]
        I["EC2 IAM Role<br/>臨時憑證"]
        L <-->|讀寫世界| W
        T -->|觸發| B
        W -->|世界資料| B
        I -.->|授權| B
    end
    C <-->|UDP 30000| L
    C -->|HTTPS GET| M
    B -->|限定 backups/ 寫入| S["S3 私有備份 bucket<br/>Versioning"]
    S -->|30 日且大於 1 MiB| IA["S3 Standard-IA"]
    D["DLM 每日排程<br/>依磁碟標籤選取"] -->|建立及輪替| Q["EBS 加密快照<br/>保留最近 7 份"]
    W -->|磁碟資料| Q
    S -.->|授權復原| R["隔離驗證與核准復原"]
    Q -.->|磁碟重建方案| R
    R -.->|驗證後切換| W
```

- **應用資料層：** 每五分鐘保留世界資料封存檔，可選擇時間點進行資料復原，不必優先重建主機。
- **磁碟層：** EBS 快照支援磁碟重建等災難復原情境。
- **物件層：** Versioning 保護備份物件歷史，不等於獨立異地備份。
- **媒體隔離：** 公開素材絕不與世界、玩家或私人設定混放。
- **權限隔離：** 常態備份、短期媒體上傳及正式復原所需權限不同。

### 3.2 Backup Solution（備份方案比較）

| 比較項目 | S3 世界備份（主要） | EBS Snapshot（第二層） | S3 Versioning（防誤刪） |
|---|---|---|---|
| 保護範圍 | 世界 SQLite 資料庫、世界設定檔 | 指定 20 GiB EBS 磁碟區 | 備份物件歷史版本 |
| 方式 | SQLite API、tar.gz、S3 上傳 | DLM 依磁碟標籤建立快照 | 物件版本、delete marker |
| 頻率 | 5 分鐘；維護前可手動觸發 | 每日 09:00 UTC（台北 17:00）開始排程 | 每次寫入或一般刪除 |
| 保存策略 | 大於 1 MiB 的目前版本 30 日後轉 Standard-IA；未設到期刪除 | 最近 7 份 | 非目前版本未設到期刪除 |
| RPO 設計目標 | 約 5 分鐘（須排程、上傳及可復原） | 約每日一個復原點（須排程成功，實際間隔可能較長） | 依仍保存的有效物件版本 |
| RTO | 待 E5 復原量測 | 待磁碟重建演練量測 | 待 E4 正式演練量測 |
| 存取安全 | 私有 bucket；常態僅寫入；復原另授權 | 獨立 DLM service role；AWS KMS 加密 | 僅受授權者復原，避免永久刪除版本 |
| 復原情境 | 地圖、玩家、資料庫毀損 | 磁碟故障或重建 | 備份遭誤刪、覆寫 |
| 實測 | 手動與排程上傳成功 | 首份自動快照 Completed、100% | 測試物件多版本、delete marker 復原 |

三者是互補的保護機制；尚未設定跨區域或跨帳號備份，不能宣稱具備區域性災難的完整容錯。EBS 快照不保證應用資料一致性，各 SQLite 備份亦不保證跨資料庫同一瞬間一致，需以實際復原確認。

### 3.3 E4／E5 與磁碟復原策略

| 情境 | 復原方案 | 驗證 |
|---|---|---|
| E4：備份誤刪或覆寫 | 核對 object key、版本與 delete marker，由受授權身分復原 | 物件恢復可讀、內容及版本正確、用時 |
| E5：世界資料毀損 | 隔離下載檢查 archive；保護現況、協調停服及暫停排程，核准後還原與重啟 | 世界、玩家資料、登入、容器、排程與新備份；實測 RPO/RTO |
| EBS 故障 | 從有效快照建立替代磁碟，先保留原磁碟與回滾手段 | 磁碟內容、加密、掛載及服務運行 |

詳見 [E4／E5 復原方案](E4-E5-recovery.md)。測試物件版本復原已有證據，世界復原僅有準備紀錄；不將正式 E4/E5 或 EBS 復原標為通過。

## 4. 實作環境

### 4.1 雲端及本機環境

| 項目 | 實作值 |
|---|---|
| AWS Region | ap-southeast-2（雪梨） |
| 專案／EC2／容器 | luanti-game / luanti-server / luanti-server |
| EC2 / OS | 團隊 R1 文件列示 t3.micro、Amazon Linux 2023 |
| 遊戲通訊埠 | UDP 30000 |
| EBS 容量／加密 | 20 GiB；R1 文件列示 gp3；已加密，KMS alias aws/ebs |
| EBS 標籤 | Name=luanti-server-ebs；Project=luanti-game |
| 主機管理 | AWS Systems Manager Session Manager |
| IAM Role / 備份 policy | luanti-ec2-role / luanti-s3-backup-policy |
| 備份 bucket / prefix | `<BACKUP_BUCKET>` / backups/（私有） |
| 媒體 bucket / prefix | `<MEDIA_BUCKET>` / media/（獨立公開唯讀前綴） |
| DLM policy / Schedule | luanti-r4-ebs-snapshot-policy / luanti-daily-snapshot |
| DLM 執行角色 | AWSDataLifecycleManagerDefaultRole |
| Lifecycle Rule | luanti-r4-backup-lifecycle |
| 客戶端 | Windows Luanti 5.18.1，首次登入實測 |

環境依 2026-12-22 實機截圖及團隊 main ZIP 整理，未重新即時查詢 AWS。私人 bucket 名稱、完整 ARN、帳號／磁碟／快照 ID、IP、個人帳密不寫入公開版。

### 4.2 主機路徑及掛載

| 主機路徑 | 容器路徑／用途 | 存取 |
|---|---|---|
| /opt/luanti/data | /var/lib/minetest | RW |
| /opt/luanti/games | /var/lib/minetest/.minetest/games | RO |
| /opt/luanti/mods | /var/lib/minetest/.minetest/mods | RO |
| /opt/luanti/config | /etc/minetest | RO |
| /opt/luanti/data/.minetest/worlds/world | 世界備份來源 | 世界資料讀寫 |
| /usr/local/sbin/luanti-r4-world-backup.sh | 備份腳本 | systemd 執行 |
| /etc/systemd/system/luanti-r4-backup.service | Type=oneshot | User=root |
| /etc/systemd/system/luanti-r4-backup.timer | 每 5 分鐘排程 | OnCalendar=*-*-* *:00/5:00 |
| /opt/luanti/config/minetest.conf | 伺服器設定 | R2 維護 |
| %APPDATA%/Minetest/minetest.conf | Windows 客戶端設定 | 本次實測路徑 |
| %APPDATA%/Minetest/debug.txt | Windows 客戶端日誌 | 驗證時 verbose，之後 action |

## 5. 實作步驟

以下按任務整理已執行操作與復核方式。占位符由授權人員依實機填入；不在正式環境直接執行未核對的設定或復原動作。各任務詳細命令、設定檔、排錯與截圖均另有文件。

### 5.1 T07 — IAM Role 與最小權限

1. 確認 EC2 使用 luanti-ec2-role instance profile，而非把長期金鑰寫入腳本。
2. 建立並附掛自訂備份 policy： s3:PutObject、s3:AbortMultipartUpload 限指定 bucket 的 backups/*；保留 SSM 與 CloudWatch 所需政策。
3. 驗證指定前綴寫入成功、前綴外寫入及 GetObject 被拒絕。
4. 確認備份服務以 root 執行；查核 ssm-user、root 的憑證檔及環境變數，確認 STS 身分。
5. 追加查核 root AWS CLI 的 provider，避免輸出金鑰值及尾碼。

```bash
sudo systemctl show luanti-r4-backup.service -p User -p Group -p EnvironmentFiles
sudo -H aws configure list | awk '
/access_key/ { print "access_key: " ($0 ~ /iam-role/ ? "iam-role" : "provider not confirmed") }
/secret_key/ { print "secret_key: " ($0 ~ /iam-role/ ? "iam-role" : "provider not confirmed") }'
```

![T07 — root CLI 憑證來源](evidence/T07-19-iam-role-provider-confirmed.png)

詳見 [T07 完整紀錄](T07-IAM.md) 與 [IAM policy 範本](config/iam-s3-backup-policy.json.template)。

### 5.2 T08 — 世界備份、版本控制、systemd 排程

1. 建立獨立私有 S3 bucket、封鎖公開存取，啟用 Versioning。
2. 確認世界來源目錄，將資料備份到新建暫存目錄。
3. 使用 Python sqlite3 backup API 分別備份 SQLite 資料庫，執行 PRAGMA quick_check；另複製其他一般檔案。
4. 建立 UTC 時間命名 tar.gz，tar -tzf 檢查封存檔可讀，以 EC2 Role 上傳 backups/。
5. 設定 service，每次執行一輪備份；timer 每 5 分鐘執行。
6. 使用測試物件驗證多版本、delete marker 與復原，不任意刪除正式世界備份。
7. 與 R2 協調重啟時暫停 timer，確認備份 service 不在執行，完成手動備份；服務恢復後重新啟動 timer。

備份來源包含 auth.sqlite、map.sqlite、mod_storage.sqlite、players.sqlite、env_meta.txt、force_loaded.txt、ipban.txt、map_meta.txt、world.mt。

| 腳本階段 | 方法與目的 |
|---|---|
| 初始化 | set -euo pipefail、umask 077、mktemp；失敗停止並保護單次暫存目錄 |
| 前置驗證 | 檢查世界路徑、world.mt、map.sqlite 及 STS 角色 |
| 備份資料 | 遞迴複製，拒絕 symlink 與非一般檔案；以 SQLite API 備份，跳過 WAL/SHM/journal sidecar |
| 資料檢查 | PRAGMA quick_check；Python 階段 timeout 120s |
| 壓縮及上傳 | tar.gz、tar -tzf、aws s3 cp；上傳成功才輸出 SUCCESS |
| 清理 | EXIT trap 清除本次暫存目錄 |

```bash
sudo bash -n /usr/local/sbin/luanti-r4-world-backup.sh
sudo systemctl status luanti-r4-backup.timer --no-pager
sudo systemctl list-timers --all luanti-r4-backup.timer
sudo journalctl -u luanti-r4-backup.service -n 25 --no-pager
```

![T08 — 實機 service 與 timer](evidence/T08-30-systemd-service-and-timer.png)

詳見 [T08 完整紀錄](T08-S3-backup.md)、[部署腳本的脫敏轉錄](config/luanti-r4-world-backup.sh)、[service](config/luanti-r4-backup.service)、[timer](config/luanti-r4-backup.timer)。

### 5.3 T09 — EBS Snapshot 自動排程

1. EC2 → 磁碟區：確認來源容量、EBS 加密及目標標籤 Name=luanti-server-ebs。
2. EC2 → 生命週期管理員：建立 EBS Snapshot Policy，Resource type=Volume，使用 DLM 預設 service role。
3. 設定每日 09:00 UTC（台北 17:00）開始排程，保留最近 7 份，Copy tags=true。
4. 確認 policy Enabled；待 DLM 自動建立快照。
5. EC2 → 快照 → 由我擁有：確認來源磁碟、DLM 標籤、Completed、100%。

![T09 — DLM 排程](evidence/T09-07-daily-snapshot-schedule.png)

詳見 [T09 完整紀錄](T09-EBS-snapshot.md)。

### 5.4 T10 — S3 Remote Media、客戶端驗收

1. 盤點來源媒體、計算 SHA-1，依唯一 hash 準備 S3 媒體物件，以及 index.mth、ATTRIBUTION.txt。
2. 建立獨立媒體 bucket，短期授權上傳 media/。
3. 設定指定前綴的公開 HTTPS GetObject policy，不開放匿名 ListBucket、PutObject，保留 ACL 公開封鎖。
4. 驗證 index、attribution 匿名 GET 回傳 200、列舉 bucket 回傳 403；修正本機比對路徑後確認 index 一致，抽驗 3 個媒體 SHA-1。
5. 上傳完成移除臨時媒體上傳 policy。R4 與 R2 協調維護前備份，由 R2 備份設定檔、修改 remote_media 並重啟容器。
6. 確認容器、掛載、世界目錄及遠端媒體設定，服務恢復後啟動備份 timer。
7. 首次登入的 Windows Luanti 客戶端開啟 verbose，留存遠端請求、fallback、登入成功紀錄，驗證完恢復 action。

伺服器設定（R2 套用）：

```ini
remote_media = https://<MEDIA_BUCKET>.s3.ap-southeast-2.amazonaws.com/media/
```

客戶端驗收設定：

```ini
enable_remote_media_server = true
debug_log_level = verbose
```

完成驗收後改回 debug_log_level = action。日後再次測試，須區分首次下載與已有 cache 的登入。

![T10 — 客戶端成功進入遊戲世界](evidence/T10-43-game-login-success.png)

詳見 [T10 完整紀錄](T10-remote-media.md)、[媒體政策範本](config/remote-media-policy.json.template)。R2 主機端操作另見團隊 repository 的 r2-host/T10-輔助R4-遠端媒體設定.md。

### 5.5 T11 — S3 Lifecycle 成本分層

1. 進入備份 bucket → 管理 → 建立生命週期規則。
2. 規則名稱 luanti-r4-backup-lifecycle，前綴 backups/，物件大小大於 1 MiB（1,048,576 bytes）。
3. 選擇轉移目前版本，物件建立後 30 日轉 Standard-IA。
4. 不配置非目前版本移轉、到期刪除或永久刪除。
5. 建立後確認 Enabled；符合條件的備份滿 30 日後再確認實際轉移。

![T11 — 30 日後 Standard-IA](evidence/T11-03-lifecycle-standard-ia-day30-redacted.png)

詳見 [T11 完整紀錄](T11-lifecycle.md) 與 [Lifecycle JSON 範本](config/s3-lifecycle.json.template)。

## 6. 成果驗證

### 6.1 任務驗收表

**課程任務驗收：T07～T11 已全數符合要求（5/5）。** 此為依老師任務表與實作證據的驗收判定，非宣稱老師已正式評分或所有長期測試均已完成。

| 任務 | 當時實測與結果 | 狀態及證據 |
|---|---|---|
| T07 權限 | 指定前綴上傳成功，前綴外寫入、GetObject 拒絕 | 驗收通過：[權限測試](evidence/T07-14-iam-s3-write-and-denials-redacted.png) |
| T07 憑證 | ssm-user、root 預設 credentials/config 不存在、三憑證環境變數均未設定；STS 為 assumed-role/luanti-ec2-role，root CLI 兩欄 iam-role | 指定身分已驗證：[檢查](evidence/T07-17-credential-source-verification-redacted.png)、[provider](evidence/T07-19-iam-role-provider-confirmed.png)；非全機掃描 |
| T08 版本復原 | 測試物件多版本、delete marker 與復原 | 已驗證：[marker](evidence/T08-17-delete-marker-visible-redacted.png)、[復原](evidence/T08-09-recovered-versions-redacted.png) |
| T08 自動備份 | 實機 bash -n 通過，維護前手動及維護後排程 SUCCESS | 驗收通過：[語法](evidence/T08-31-backup-script-syntax-verified.png)、[S3 列表](evidence/T10-37-s3-backup-before-restart-redacted.png)、[日誌](evidence/T10-39-backup-timer-resumed-success-redacted.png) |
| T09 Snapshot | 老師要求已經產生至少一份快照；17:20:03 開始自動建立，來源 20 GiB、完整快照大小 2.54 GiB、Completed、100%、DLM managed、已加密 | **驗收通過**：[列表](evidence/T09-12-snapshot-completed-list-redacted.png)、[標籤](evidence/T09-13-snapshot-completed-dlm-tags-redacted.png)。保留輪替屬後續維運觀察 |
| T10 S3 媒體 | 556 個唯一 hash，含 index 及 attribution 共 558 物件；匿名 GET 200、list 403，index 一致、3 個抽驗 SHA-1 相符 | 已驗證：[物件數](evidence/T10-25-s3-558-final-count-redacted.png)、[HTTP](evidence/T10-32-anonymous-http-validation-initial-cmp-error-redacted.png)、[SHA-1](evidence/T10-34-remote-media-sha1-verified.png) |
| T10 客戶端 | 首次登入成功；560 遠端請求、596 筆媒體載入、36 個 fallback | 驗收通過：[登入](evidence/T10-43-game-login-success.png)、[日誌](evidence/T10-45-remote-media-final-counts-redacted.png) |
| T11 Lifecycle | 老師要求生命週期規則已生效；backups/、大小 > 1 MiB、30 日後 Standard-IA、Enabled | **驗收通過**：[篩選](evidence/T11-02-lifecycle-prefix-minsize-redacted.png)、[Enabled](evidence/T11-04-lifecycle-enabled-redacted.png)。實際到期轉移屬後續維運觀察 |

E4／E5 為獨立的正式事故復原演練；目前具備測試物件版本復原及世界復原準備紀錄，正式演練及實測 RPO/RTO 仍待進行，不混入 T07～T11 的任務完成判定。

### 6.2 遠端媒體數據

| 指標 | 數值 |
|---|---:|
| 來源媒體檔 | 560 |
| 唯一 SHA-1 | 556 |
| 重複內容差額 | 4 |
| S3 物件（含 index、attribution） | 558 |
| 客戶端 S3 媒體請求 | 560 |
| 客戶端載入媒體 | 596 |
| 伺服器 fallback | 36 |
| 遠端請求／載入筆數的概略比率 | 560 / 596 ≈ 94.0% |

![首次登入的媒體統計](evidence/T10-45-remote-media-final-counts-redacted.png)

請求數、載入數、唯一物件數不同。94% 是本次日誌的檔案請求比例估算，不是遠端 GET 成功率的獨立計量，也不是實測流量、下載時間或成本節省率；36 個檔案由伺服器補發後仍成功登入。

## 7. 故障排除

### 7.1 實際遇到的情況

| 問題 | 原因或判斷 | 處理結果 |
|---|---|---|
| T07 憑證來源顯示遮蔽金鑰尾碼 | 原 awk 欄位解析錯誤 | 更正只輸出 provider，root 兩欄均 iam-role；原圖憑證欄位完全遮蔽 |
| T07 測試回傳 AccessDenied | 刻意驗證前綴外寫入與 GetObject 限制 | 預期拒絕，指定前綴仍寫入成功，不因此放寬權限 |
| T10 初次 cmp 錯誤 | 本機比對路徑指向不存在的 /index.mth，HTTP GET 已回傳 200 | 修正路徑後再次比對，後續 index 與 SHA-1 抽驗一致 |
| T08/T10 重啟後需恢復備份 | 維護期間暫停 timer | R2 回報恢復，確認容器、世界及設定後重啟 timer，新備份 SUCCESS |
| T09 17:00 過後尚無快照 | DLM 不是保證整點開始建立 | 保持 policy 啟用並核對標籤；17:20:03 自動開始，之後完成 100% |
| T10 有 36 個遠端媒體 fallback | 遠端未能提供全部所需媒體；未逐檔確認原因 | 伺服器補發後成功登入；可於後續比對索引與遠端物件改善命中率 |

依 [AWS DLM 官方說明](https://docs.aws.amazon.com/ebs/latest/userguide/snapshot-ami-policy.html)，自訂快照排程的建立作業會在指定時間後的一小時內開始；不代表一小時內完成。

### 7.2 日後排障建議（非本次額外發生的事故）

| 現象 | 優先檢查 |
|---|---|
| 沒有新備份 | timer、下一次觸發時間、journal、IAM role、前綴、磁碟空間及網路；由授權者查 S3 清單 |
| 備份無法復原 | 不覆蓋正式世界；保留原檔，改選其他正常復原點、隔離檢查 SQLite 及 archive |
| DLM 不建立快照 | Region、policy 狀態、目標標籤大小寫、service role、排程窗口 |
| 媒體無法下載 | remote_media、index、HTTPS、bucket policy、帳戶與 bucket 層公開封鎖 |
| Lifecycle 未轉換 | Enabled、prefix、物件大小、年齡、目前／非目前版本；不因測試而加入刪除規則 |

## 8. 安全性與成本考量

### 8.1 安全性

| 風險 | 本次措施或後續建議 |
|---|---|
| 長期 Key 外洩 | EC2 Role 臨時憑證，已驗證指定執行身分 |
| 權限過大 | S3 限備份寫入前綴；復原讀取另授權 |
| 世界資料外洩 | 私人備份 bucket 封鎖公開存取；原始 archive、auth.sqlite 不上傳 GitHub |
| 媒體公開範圍過大 | 指定 media/ HTTPS GetObject，不開放匿名 ListBucket、PutObject；上傳完成移除臨時 policy |
| 帳戶層公開封鎖變更 | S3 採較嚴格的有效限制；若因媒體調整帳戶層公開封鎖，須核對其他 bucket 仍維持私有 |
| 磁碟／快照曝露 | 已觀察加密（aws/ebs）；不公開共享 |
| GitHub 曝露私密資訊 | 遮蔽帳號、ID、IP、個人名稱等；設定以占位符，禁止提交憑證及原始資料 |

Versioning 不等同不可竄改備份。具永久刪除版本權限的身分仍可能刪除資料；Object Lock、跨帳號備份等更高保護方案可供未來評估，尚未部署。

### 8.2 儲存成本分析

- 每 5 分鐘排程，理論上每天 288 份；連續 30 天約 8,640 份。假設每份 3 MiB，30 天新增備份約 25.3 GiB（不含額外手動備份及其他版本，示意估算而非帳單實測）。
- 每份封存檔為獨立物件，不代表增量備份；版本控制中的各個版本也會占用儲存容量。
- Standard-IA 可適用較低頻率存取資料，但有轉換請求、資料取回費及最低 30 日儲存期間的考量。大小門檻可限制轉換範圍；尚未取得實際費用及轉換後成本，不聲稱一定省費。
- EBS 保留最近 7 份快照可控制數量。實際快照儲存費需看保存資料與增量變化，不以 20 GiB × 7 當作實際帳單。
- 目前 Lifecycle 沒有到期刪除規則，資料與物件數仍可持續累積。應由 R1 與 R4 依課程要求、預算、復原保存需求，確認長期保留期限，才決定是否設定清理。

## 9. 跨角色協作

以下依團隊 main ZIP 與本次回報整理；後續建議不代表其他角色已執行額外修改。

| 角色 | 本案依賴／已知分工 | 後續交接 |
|---|---|---|
| R1 值班指揮 | 專案整合、預算、進度、PR 審查合併 | 接收 T07～T11 證據；確認維護窗口、復原演練及保留策略 |
| R2 主機工程師 | EBS／Docker／伺服器設定；輔助 T10 主機端修改及重啟 | 維護前通知 R4 備份，復原／回滾時協助停服、重啟及服務驗收 |
| R3 網路工程師 | 網路規則、遊戲連接及 Session Manager 前提 | 遠端媒體、S3 上傳或登入連線異常時協助檢查 |
| R5 監控工程師 | 維護主機監控與告警；EC2 role 保留 CloudWatch Agent policy | 可協作評估備份失敗與磁碟告警；尚未驗證專用備份告警 |
| R6 紀錄稽核工程師 | 團隊 R6 文件記載 T19 需備份 bucket 名稱及 CloudWatchAgentServerPolicy 依賴 | 實際 bucket 資源資訊透過私人管道提供；正式 E4/E5 事件紀錄和稽核協作 |

**T10 實際協作：** R4 暫停 timer、完成維護前備份 → R2 備份 minetest.conf、設定 remote_media、重啟容器 → R2 回報恢復 → R4 確認容器、世界與設定、恢復 timer → 客戶端登入及遠端媒體驗收。

正式停服、資料替換或權限變更須先經 R1 協調並保留回滾手段。

## 10. 結論與交接

### 10.1 實作結論

**課程任務 T07～T11 已全數符合驗收條件（5/5）。** 以 IAM Role 執行最小權限備份、每 5 分鐘將世界封存檔上傳私人 S3、建立每日 EBS 自動快照且首份已完成、提供獨立 S3 遠端媒體並成功登入，以及啟用 30 日後 Standard-IA 分層規則。

首份自動快照、重啟前後備份及媒體登入均有實測證據。T09 已符合至少一份快照的驗收要求，T11 已符合生命週期規則生效的驗收要求，不必等待第 8 份快照或第 30 日的物件實際轉移才列為完成。正式事故復原仍須另行演練；長期維運觀察不影響上述課程完成判定。

### 10.2 日常維護速查

```bash
# 確認容器、備份排程及最近成功紀錄
sudo docker ps --filter name=luanti-server
sudo systemctl is-enabled luanti-r4-backup.timer
sudo systemctl is-active luanti-r4-backup.timer
sudo systemctl list-timers --all luanti-r4-backup.timer
sudo journalctl -u luanti-r4-backup.service -n 25 --no-pager

# 只檢查腳本語法，不執行備份
sudo bash -n /usr/local/sbin/luanti-r4-world-backup.sh
```

| 項目 | 建議頻率 | 正常判斷 |
|---|---|---|
| 容器及 timer | 每日／維護前後 | 容器 Up、timer active (waiting)、下次觸發正常 |
| 備份 journal 與 S3 | 每日／維護後 | SUCCESS，授權者確認新物件 |
| EBS Snapshot | 每日 | 新快照 Completed、DLM 標籤正確，後續確認保留數 |
| Lifecycle／成本 | 定期 | 規則 Enabled、合格舊物件轉移結果及保存量 |
| IAM／公開存取 | 政策變更後 | 備份私有、媒體指定前綴 HTTPS 唯讀、臨時上傳權限已移除 |

### 10.3 後續演練、維運觀察及交接

**E4／E5 正式事故復原演練待辦（獨立於 T07～T11 課程驗收）：**

- [ ] E4 正式版本復原演練及用時。
- [ ] E5 正式世界復原、遊戲與玩家資料比對、RPO/RTO 量測。

**後續維運觀察及精進建議（非本次 T07～T11 驗收缺項）：**

- 觀察 EBS 第 8 份快照建立後的保留輪替；另安排磁碟重建與回滾演練。
- 觀察 T11 合格備份在建立滿 30 日後的實際 Standard-IA 轉移結果。
- 確認長期保存期限及費用，才決定是否設定過期清理。
- 評估備份失敗告警、隔離復原及跨帳號／跨區域保護。

**文件交接：** 依團隊流程由 R1 審核剩餘任務 PR 並合併。

### 10.4 文件及交接

| 類別 | 文件 |
|---|---|
| 任務詳情 | [T07 IAM](T07-IAM.md) · [T08 世界備份](T08-S3-backup.md) · [T09 快照](T09-EBS-snapshot.md) · [T10 媒體](T10-remote-media.md) · [T11 Lifecycle](T11-lifecycle.md) |
| 復原操作 | [E4／E5 Runbook](E4-E5-recovery.md) · [E5 世界還原手冊](restore-e5-guide.md)（腳本尚未在 AWS 執行） |
| CloudFormation | [沿用現有資源手冊](ADOPT.md)（2026-12-29 已匯入，範本在 `cfn/`，腳本在 `scripts/`） |
| 設定檔 | [config 說明](config/README.md)（實機轉錄的腳本與脫敏範本） |
| 驗收證據 | [evidence 清單](evidence/README.md)（27 張公開候選審核圖，19 張黑框遮蔽） |

R4 依團隊規範在自己的 r4-backup 分支、資料夾作業，每個任務獨立 PR，由 R1 審核，不直接推送 main。原始截圖、私人索引、真實備份、憑證及玩家資料不得提交公開 repository。

### 10.5 技術參考

- [AWS IAM：Role 使用情境](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_common-scenarios.html)
- [AWS S3：Versioning 工作流程](https://docs.aws.amazon.com/AmazonS3/latest/userguide/versioning-workflows.html)
- [SQLite Online Backup API](https://www.sqlite.org/backup.html)
- [AWS EBS：DLM 自訂快照排程](https://docs.aws.amazon.com/ebs/latest/userguide/snapshot-ami-policy.html)
- [AWS S3：Lifecycle 物件生命週期](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lifecycle-mgmt.html)
- [AWS S3：Lifecycle 費用與疑難排解](https://docs.aws.amazon.com/AmazonS3/latest/userguide/troubleshoot-lifecycle.html)
- [AWS S3：Block Public Access](https://docs.aws.amazon.com/AmazonS3/latest/userguide/configuring-block-public-access-bucket.html)

官方資料用於解釋技術原理及限制；本專案實作成果仍以當時的 CLI、AWS Console 及客戶端紀錄為準。
