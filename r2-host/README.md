# R2 主機工程師（r2-host）

本資料夾放 R2 的任務說明、設定與驗收證據。

| 任務 | 文件 | 狀態 |
|---|---|---|
| T02 固定 IP（Elastic IP） | [`R2-T02-彈性IP.md`](R2-T02-彈性IP.md) | ✅ |
| T03 User Data 與開機自動上線 | [`R2-T03-開機自動上線.md`](R2-T03-開機自動上線.md) | ✅ |
| T04 EBS 硬碟加密 | [`R2-T04-EBS硬碟加密.md`](R2-T04-EBS硬碟加密.md) | ✅ |
| T05 資源標籤 | [`R2-T05-資源標籤.md`](R2-T05-資源標籤.md) | ✅ |
| T10 遠端媒體設定（主機端，任務由 R4 負責） | [`R2-T10-遠端媒體設定.md`](R2-T10-遠端媒體設定.md) | ✅ 主機端完成 |
| 設定檔 | [`config/`](config/) | |
| 驗收截圖 | [`evidence/`](evidence/) | |

## 設定檔

| 檔案 | 說明 |
|---|---|
| [`config/minetest.conf`](config/minetest.conf) | Luanti 伺服器設定：伺服器名稱、連接埠 30000、人數上限 30、玩家預設權限、Metrics 端點、材質下載位置 `remote_media`（T10，R4 的 S3 桶） |

## 公開內容

彈性 IP 只寫前兩段，AWS 帳號 ID 和玩家名稱一律遮蔽。

<!-- 24in -->
