# T10 — S3 遠端媒體

## Solution
獨立媒體 S3 bucket 在 ap-southeast-2 提供 media/ 前綴的 HTTPS GetObject；不開放 ListBucket、PutObject。保留 ACL 公開封鎖；允許指定公開唯讀 policy。授權短期上傳後將其移除。備份 bucket 保持私有。

由 R2 配合部署 remote_media 設定與重啟，R4 檢查資料及客戶端行為。

~~~ini
remote_media = https://<MEDIA_BUCKET>.s3.ap-southeast-2.amazonaws.com/media/
~~~

客戶端首次測試：

~~~ini
enable_remote_media_server = true
debug_log_level = verbose
~~~

驗證完成後恢復 action 日誌層級。

## 驗證結果
- 560 個來源檔，556 個唯一 SHA-1；重複內容 4 個。
- 556 個 hash 物件、index.mth、ATTRIBUTION.txt，共 558 物件。
- 本機與遠端 index 逐位元相符，3 個抽樣媒體檔 SHA-1 一致。
- 匿名 HTTPS index/attribution GET 成功，bucket list 403。
- 客戶端首次登入成功；日誌 560 次 S3 media 請求、596 個已載入媒體、36 檔由伺服器補發。約 94% 是檔案請求比例估算，非位元組節省或速度提升實測。
- 仍需注意帳戶層公開封鎖設定及其他 bucket 的獨立保護。不要公開世界資料、帳號資訊與未檢查的日誌。

保留授權與 ATTRIBUTION 資訊；不將遊戲素材直接複製進報告倉庫。

![S3 媒體物件總數](evidence/T10-25-s3-558-final-count-redacted.png)

![HTTPS 公開唯讀政策](evidence/T10-31-public-read-policy-saved-redacted.png)

![匿名 GET 200、ListBucket 403 與初次 cmp 路徑錯誤](evidence/T10-32-anonymous-http-validation-initial-cmp-error-redacted.png)

初次 cmp 因本機比對路徑指向不存在的 /index.mth 而失敗；後續修正本機路徑再驗證，並非遠端 HTTP 存取失敗。

![遠端媒體 SHA-1 抽驗](evidence/T10-34-remote-media-sha1-verified.png)

![上傳完成後移除臨時媒體政策](evidence/T10-35-temp-media-policy-detached-redacted.png)

![客戶端成功登入](evidence/T10-43-game-login-success.png)

![首次登入遠端媒體請求與 fallback 統計](evidence/T10-45-remote-media-final-counts-redacted.png)
