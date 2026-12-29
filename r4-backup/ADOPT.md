# R4 沿用現有資源手冊（匯入 CloudFormation）

> 把 T07～T11 現有的資源交給 CloudFormation 管理。不重建、不搬動備份，也不換主機。
> 狀態（2026-12-29）：**步驟 1 已在 AWS 完成**，步驟 2（每小時快照、備份刪除直接通知）**尚未套用**。

## 匯入結果（2026-12-29，台灣時間）

| 檢查 | 結果 |
|---|---|
| 變更集 | 匯入 7 項，刪除 0、取代 0，R1 確認後執行 |
| stack `luanti-r4-storage` | `IMPORT_COMPLETE` |
| 範本與現況比對（`adopt-r4.py check` 的內容） | 7 項資源的設定都一致 |
| 偏移偵測 | 6 項一致；S3 媒體庫的桶政策不支援偵測，只由上一列的比對確認 |
| 驗收 `verify-r4.py --host`（15:40） | 通過 14、未通過 0、待確認 2 |
| 備份 | 照常產生，最新一份 15:40，近 20 分鐘 4 份 |

待確認的 2 項：玩家從 S3 媒體庫下載材質（要用客戶端紀錄佐證）、備份刪除直接通知（尚未啟用）。

**用詞**：「S3 儲存庫」是放世界存檔備份的桶，桶名開頭是 `luanti-world-backup-`；「S3 媒體庫」是放材質媒體的桶，桶名開頭是 `luanti-media-`。

## 範圍

| 任務 | 匯入的資源 | 範本中的名稱 |
|---|---|---|
| T07 | 主機角色、執行個體設定檔、備份寫入政策 | `HostRole`、`HostInstanceProfile`、`BackupWritePolicy` |
| T08、T11 | S3 儲存庫（含版本控制與生命週期） | `BackupBucket` |
| T09 | EBS 快照排程 | `SnapshotPolicy` |
| T10 | S3 媒體庫與桶政策 | `MediaBucket`、`MediaBucketPolicy` |

不在範圍內：主機、磁碟（R2）、網路（R3）、告警與 SNS（R5）、稽核（R6）。DLM 預設服務角色只引用，不匯入。

## 分兩步

| 步驟 | 範本 | 會改變什麼 |
|---|---|---|
| 1. 原樣匯入 | [`cfn/03-r4-import.yaml`](cfn/03-r4-import.yaml) | 只交給 CloudFormation 管理，設定和資料不變 |
| 2. 改善 | [`cfn/04-r4-improve.yaml`](cfn/04-r4-improve.yaml) | 保留每天一次的快照（7 份），另加每小時一次（24 份）；R5 的主題就緒後可啟用備份刪除直接通知 |

每個資源的 `DeletionPolicy` 和 `UpdateReplacePolicy` 都是 `Retain`，刪除 stack 時資源會留下。
匯入對照檔是 [`config/r4-import-resources.json.template`](config/r4-import-resources.json.template)，實際名稱由腳本在執行時填入，不寫進 repo。

## 操作

第 1～4 步已執行過，**不要重跑匯入**；stack 已存在時，腳本也會拒絕再匯入一次。之後要確認現況，用 `check`、`drift` 和 `verify-r4.py`，都不會改變資源。

區域切到雪梨，開啟 CloudShell，在 `r4-backup/scripts` 執行。匯入前先用 `python3 inventory-r4.py` 盤點現有資源（只查詢）；輸出含資源名稱，不要公開。

**1. 比對現況和範本（只查詢）**

```bash
python3 adopt-r4.py check
```

CloudFormation 匯入時[不會檢查範本是否和實際設定相同](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/import-resources-manually.html)，所以由腳本逐項比對。有任何差異就停下。

**2. 產生匯入的變更集**

```bash
python3 adopt-r4.py plan import
```

這一步不改變任何資源，只會在 CloudFormation 多出一個等待執行的變更集，stack 狀態顯示 `REVIEW_IN_PROGRESS`。把輸出中標示的摘要貼到 Slack，等 R1 確認。

**3. R1 確認後執行**

```bash
python3 adopt-r4.py apply <變更集名稱>
```

腳本只執行 R1 看過的那一個變更集。執行前會重新比對現況，出現刪除、取代或匯入以外的動作就停止，最後要由人輸入 `yes`。完成後會自動再比對一次，並做偏移偵測。

**4. 確認備份正常**

```bash
python3 verify-r4.py
```

**5. 改善快照**：前面都正常後，用同樣的方式再做一次：

```bash
python3 adopt-r4.py plan improve
python3 adopt-r4.py apply <變更集名稱>
```

每小時快照的第一次，排在產生變更集後約 30 分鐘。DLM 會在排定時間後的一小時內開始拍。若 R1 較晚才確認而錯過時間，就從之後的整點排程開始。

**6. 啟用備份刪除直接通知（等 R5，選做）**：接到 R5 共用的 `luanti-alarms`。先請 R5 完成三件事：

- 主題政策**加上**允許 S3 儲存庫發布的一段，保留原有內容，見下方。
- 確認主題的加密方式允許 S3 發布。
- 轉發到 Slack 的程式能處理 S3 的訊息格式，包含設定時的測試訊息 `s3:TestEvent`。

要加進主題政策的一段：

```json
{
  "Sid": "AllowR4BackupBucketNotice",
  "Effect": "Allow",
  "Principal": { "Service": "s3.amazonaws.com" },
  "Action": "SNS:Publish",
  "Resource": "<SNS_TOPIC_ARN>",
  "Condition": {
    "ArnEquals": { "aws:SourceArn": "arn:aws:s3:::<BACKUP_BUCKET>" },
    "StringEquals": { "aws:SourceAccount": "<ACCOUNT_ID>" }
  }
}
```

R6 在 #24 也評估同樣的通知。S3 儲存庫的通知設定只由這份範本管理，請 R6 不要另外到主控台設定，否則會互相覆蓋。

再執行：

```bash
python3 adopt-r4.py plan improve --topic-arn '<SNS_TOPIC_ARN>'
```

## 出問題時

| 情況 | 處理 |
|---|---|
| `check` 顯示差異 | 不要改 AWS 設定來配合。由 R4 修正範本後重做 |
| 變更集出現刪除或取代 | 腳本不會執行。把摘要給 R1 看，修正範本 |
| 匯入失敗 | CloudFormation 會退回，資源保留原狀。記下錯誤訊息 |
| 不想執行已產生的變更集 | 在 CloudFormation 主控台刪除那個變更集即可，不影響資源 |

匯入後，這些資源改由範本管理，不要再到主控台手動修改，否則範本會和實際設定不同。
