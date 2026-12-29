# R2 主機工程師（r2-host）

本資料夾放 R2 的任務說明、設定與驗收證據。

| 任務 | 文件 | 狀態 |
|---|---|---|
| T02 固定 IP（Elastic IP） | [`T02-彈性IP.md`](T02-彈性IP.md) | ✅ |
| T03 EBS 硬碟加密 | [`T03-EBS硬碟加密.md`](T03-EBS硬碟加密.md) | ✅ |
| T04 User Data 與開機自動上線 | [`T04-開機自動上線.md`](T04-開機自動上線.md) | ✅ |
| T05 資源標籤 | [`T05-資源標籤.md`](T05-資源標籤.md) | ✅ |
| 輔助 T10：遠端媒體設定（主機端，任務由 R4 負責） | [`T10-輔助R4-遠端媒體設定.md`](T10-輔助R4-遠端媒體設定.md) | ✅ 主機端完成 |
| 第二次測試：主機納入 CloudFormation | [`CloudFormation-主機匯入.md`](CloudFormation-主機匯入.md) | ✅ 主機、硬碟完成；固定 IP 未納入 |
| 設定檔 | [`config/`](config/) | |
| 驗收截圖 | [`evidence/`](evidence/) | |

## 設定檔

| 檔案 | 說明 |
|---|---|
| [`config/minetest.conf`](config/minetest.conf) | Luanti 伺服器設定：伺服器名稱、連接埠 30000、人數上限 30、玩家預設權限、Metrics 端點、材質下載位置 `remote_media`（T10，R4 的 S3 桶） |
| [`config/luanti-import.yaml`](config/luanti-import.yaml) | CloudFormation 範本：現有主機和硬碟的設定，堆疊 `r2-luanti-host` 使用 |

<!-- 24in -->
