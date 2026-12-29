# R6｜AWS Config 記錄器

- 負責：R6 紀錄稽核工程師（記錄器）；R3 網路工程師（Config 規則）
- 區域：亞太區域（雪梨）ap-southeast-2
- 建立時間：2026-12-29 15:09（台灣時間）
- 對應 Issue：[#24](https://github.com/dong920324/luanti-repo/issues/24)

## 為什麼要開

AWS Config 記錄器會保存資源「變成什麼樣子」的歷史。和 CloudTrail 一起看，就能回答事故的兩個問題：

| 工具 | 回答 | 負責 |
| --- | --- | --- |
| CloudTrail | 誰、幾點、從哪裡、做了什麼操作 | R6 |
| AWS Config 記錄器 | 操作之後，資源的設定變成什麼樣子（含前後差異） | R6 |
| AWS Config 規則 | 現在的設定合不合規 | R3 |

同一區域整個帳號只能有一個記錄器，分工在 Slack 確認：R6 開記錄器，R3 部署規則（R3 於 15:02 同意）。

## 設定值

| 項目 | 值 | 原因 |
| --- | --- | --- |
| 記錄策略 | 特定資源類型 | 只記需要的，控制費用 |
| 資源類型 | AWS EC2 SecurityGroup | E3 攻擊的目標；R3 規則也只檢查安全群組 |
| 頻率 | 持續 | 規則一改就記錄，演練時每次刪除、加回都看得到 |
| IAM 角色 | 服務連結角色 AWSServiceRoleForConfig | AWS 自動建立，不用自己寫政策 |
| 交付管道 | 新建 S3 儲存貯體 `config-bucket-<帳號ID>` | 與世界備份桶、媒體桶、CloudTrail 桶分開 |
| SNS 主題 | 不設定 | 避免每筆設定變更都寄到 luanti-alarms |
| 資料保留期間 | 預設 7 年 | 計費依記錄的組態項目數，與保留期間無關 |
| 規則 | 精靈中不選 | 由 R3 以堆疊 `r3-config-rules` 部署 |

## 步驟

### 1. 開啟 AWS Config

主控台搜尋 AWS Config，確認右上角區域為雪梨，按「開始使用」。

不要按「1-click 設定」：它會記錄所有資源類型，費用較高。

![AWS Config 首頁](evidence/CFG-01-config-home.png)

### 2. 設定記錄方式與交付管道

1. 記錄策略選「特定資源類型」。
2. 資源類型選「AWS EC2 SecurityGroup」，頻率選「持續」。不按「新增資源類型」。
3. IAM 角色選「建立 AWS Config 服務連結角色」。
4. S3 儲存貯體選「建立儲存貯體」，名稱用預設值。
5. 「將組態變更和通知串流至 Amazon SNS 主題」不勾。
6. 按「下一個」。

![記錄方式與交付管道](evidence/CFG-02-recorder-settings.png)

### 3. 規則：全部不選

規則頁直接按「下一個」，規則由 R3 部署，避免重複。

### 4. 檢閱並確認

確認記錄的資源類型只有 AWS EC2 SecurityGroup（持續）、交付到新的 config 儲存貯體、規則 0 個，按「確認」。

![檢閱](evidence/CFG-03-review.png)

### 5. 確認記錄器在運作

確認後進入儀表板。剛啟動時資源庫存為 0、圖表無資料是正常的，第一次掃描需要幾分鐘。

![儀表板](evidence/CFG-04-dashboard.png)

左邊選「設定」，「客戶管理記錄器」顯示「開啟記錄」。

![記錄器開啟記錄](evidence/CFG-05-recorder-on.png)

### 6. 確認有記錄到安全群組

16:00 確認，左邊「資源」出現 4 個 EC2 SecurityGroup，包含目前掛在主機上的新遊戲安全群組 `sg-016c…`、保留到 12/31 的舊群組 `sg-0842…`，以及另外兩個安全群組，合規狀態都是「合規」。

![資源庫存](evidence/CFG-06-resources-sg.png)

### 7. 查看資源時間軸

點新的遊戲安全群組 `sg-016c…`（資源名稱 `r3-network-GameSecurityGroup-…`），開「資源時間軸」。

| 時間 | 事件 | 判讀 |
| --- | --- | --- |
| 14:11:49～14:11:56 | CloudTrail 事件 ×6 | R3 部署堆疊 `r3-network`：建立安全群組、規則、標籤 |
| 14:21:32、14:21:35 | CloudTrail 事件 ×2 | R3 測試自動修復（模擬刪除遊戲埠規則，Lambda 加回） |
| 15:00:26 | CloudTrail 事件 | R3 將此安全群組掛到 `luanti-server` |
| 15:09:01 | 組態變更 | 記錄器開啟後的第一筆完整設定（基準點） |
| 15:20:00 | 已停止記錄合規事件的變更 | 未記錄 `AWS::Config::ResourceCompliance`，合規狀態不保留歷史 |

判讀依時間與 R3 在 Slack 的說明推得，展開每一列可確認 `eventName` 與操作者。

- 記錄器開啟前的 CloudTrail 事件也會顯示，但「組態變更」（規則前後差異）只有 15:09 之後才有。
- 若要保留合規狀態的歷史，可另外記錄 `AWS::Config::ResourceCompliance`，需先與 R3 討論。

![資源時間軸](evidence/CFG-07-sg-timeline.png)

## 驗收

- [x] 記錄器狀態「開啟記錄」，只記錄 AWS EC2 SecurityGroup
- [x] 交付到新的 config 儲存貯體，未設定 SNS
- [x] Slack 通知 R3 部署規則（15:11）
- [x] R3 規則部署完成（15:22，堆疊 `r3-config-rules`）：`luanti-game-sg-only-game-port`、`luanti-game-sg-no-ssh`，皆為 COMPLIANT
- [x] 「資源」頁看得到安全群組：共 4 個，包含新的遊戲安全群組 `sg-016c…` 與舊的 `sg-0842…`，皆為「合規」（16:00 確認）
- [ ] 12/30 演練：安全群組被改後，「資源時間軸」看得到變更前後的規則

## 演練時怎麼用

1. 左邊選「資源」，資源類型選 EC2 SecurityGroup，點遊戲安全群組。
2. 開「資源時間軸」，找到變更的時間點，展開「組態變更」看規則前後差異。
3. 對照 CloudTrail 同一時間的 `RevokeSecurityGroupIngress`（看 eventTime 與 `userIdentity.arn`），寫進事故時間線。
4. R3 的 Lambda 自動修復、R2／R3／R4 的 CloudFormation 操作也會出現在時間軸與 CloudTrail，判讀時標註為非攻擊。

## 注意

- 截圖中的 S3 儲存貯體名稱含帳號 ID，已遮蔽；公開 repo 不放帳號 ID。
- 停止記錄：AWS Config → 設定 → 停止記錄。課程結束前由 R1 協調是否停止與刪除儲存貯體。
