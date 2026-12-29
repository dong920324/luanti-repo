# 設定檔

本目錄的 JSON 是依實作畫面及設定紀錄重建的**參考值**，T07、T10 的政策畫面已核對；含占位符，非正式逐字匯出。T08 service 與 timer 則依 2026-12-22 主機 systemctl cat 完整畫面逐行轉錄（非原檔位元組匯出），設定內容已核對。請勿直接套用。

- T07：iam-s3-backup-policy.json.template
- T08：luanti-r4-backup.service、luanti-r4-backup.timer（實機畫面轉錄）；luanti-r4-world-backup.sh（由實機 cat 輸出取得，僅將私人 S3 bucket 名稱換成 <BACKUP_BUCKET>；部署前需自行核對並填入正確值）
- T09：見 T09 設定表
- T10：remote-media-policy.json.template、T10 設定片段
- T11：s3-lifecycle.json.template

正式匯出先檢查是否含密碼、Access Key、Session Token、AWS Account ID、個資或私有設定。禁止提交憑證與資料庫。

- 匯入 CloudFormation：r4-import-resources.json.template（匯入對照檔，實際名稱由 scripts/adopt-r4.py 執行時填入，不寫進 repo）
- E4：e4-restore-policy.json.template（半自動復原的專用身分，尚未在 AWS 驗證；不要附加到主機角色）
- E5：restore-e5-policy.json.template（還原人員的臨時權限，須填到期時間，尚未在 AWS 驗證；不要附加到主機角色）
