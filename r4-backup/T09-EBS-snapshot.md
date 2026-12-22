# T09 — EBS 自動快照

## Solution
Amazon Data Lifecycle Manager 以磁碟標籤選取 EBS，設定自動快照。

| 設定項 | 實作值 |
|---|---|
| DLM policy | luanti-r4-ebs-snapshot-policy |
| 資源類型 | Volume |
| 目標標籤 | Name=luanti-server-ebs |
| Schedule | luanti-daily-snapshot |
| 頻率 | 每日 09:00 UTC（台北 17:00 起） |
| 保留 | 最多最近 7 份 |
| Copy tags | true |
| EBS 來源容量 | 20 GiB |
| 加密 | aws/ebs |

![每日排程](evidence/T09-07-daily-snapshot-schedule.png)

## 實作驗證
2026-12-22 17:20:03（台北）建立第一份 DLM 快照，最終 Completed、100%，完整快照大小 2.54 GiB；詳細資料包含 DLM managed 標籤。完整快照大小與來源磁碟區容量是不同指標。

![首份自動快照已完成 100%](evidence/T09-12-snapshot-completed-list-redacted.png)

![快照詳細資訊與 DLM 管理標籤](evidence/T09-13-snapshot-completed-dlm-tags-redacted.png)

**課程驗收結果：通過（已完成）。**

老師的驗收方式為「已經產生至少一份快照」。本案首份 DLM 自動快照已達 Completed、100%，符合驗收條件。

## 後續維運觀察

第 8 份快照建立後的保留輪替，以及以快照重建服務，屬後續維運與災難復原驗證，尚未實測；不影響本次 T09 課程驗收完成判定。
