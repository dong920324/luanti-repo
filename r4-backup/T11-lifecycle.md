# T11 — S3 Lifecycle 成本分層

## Solution

| 設定 | 實作值 |
|---|---|
| Rule | luanti-r4-backup-lifecycle |
| Status | Enabled |
| Prefix | backups/ |
| Object size | 大於 1,048,576 bytes（1 MiB） |
| Current version | 建立 30 日後轉 Standard-IA |
| Noncurrent version | 未設定 |
| Expiration | 未設定 |

## 實作驗證
AWS Console 顯示規則建立成功、Enabled，並已設定合格備份目前版本在建立滿 30 日後轉移至 Standard-IA。

**課程驗收結果：通過（已完成）。**

老師的驗收方式為「生命週期規則已生效」。目前規則已啟用並套用指定範圍，符合本次驗收條件。尚未滿 30 日，實際物件轉移屬後續維運觀察，並非本次 T11 驗收缺項。

![生命週期範圍與物件大小下限](evidence/T11-02-lifecycle-prefix-minsize-redacted.png)

![30 日後遷移 Standard-IA](evidence/T11-03-lifecycle-standard-ia-day30-redacted.png)

![生命週期規則 Enabled](evidence/T11-04-lifecycle-enabled-redacted.png)

## 設計限制
Standard-IA 適合較低頻率存取，但須考慮轉移請求、取回費用與最低儲存期間。現有策略只分層，不清理過期物件或歷史版本。團隊應確認保留期限及成本後才追加刪除規則。
