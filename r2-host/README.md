# R2 主機工程師（r2-host）

本資料夾放 R2 的任務說明、設定與驗收證據，依兩次測試分開。

| 分區 | 內容 | 位置 |
|---|---|---|
| 第一次測試（2026-12-24） | T02～T05、輔助 T10 | 本資料夾，截圖在 [`evidence/`](evidence/) |
| 第二次測試（2026-12-31） | 主機納入 CloudFormation、事故處理手冊 | [`第二次測試/`](第二次測試/) |

## 第一次測試

| 任務 | 文件 | 狀態 |
|---|---|---|
| T02 固定 IP（Elastic IP） | [`T02-彈性IP.md`](T02-彈性IP.md) | ✅ |
| T03 EBS 硬碟加密 | [`T03-EBS硬碟加密.md`](T03-EBS硬碟加密.md) | ✅ |
| T04 User Data 與開機自動上線 | [`T04-開機自動上線.md`](T04-開機自動上線.md) | ✅ |
| T05 資源標籤 | [`T05-資源標籤.md`](T05-資源標籤.md) | ✅ |
| 輔助 T10：遠端媒體設定（主機端，任務由 R4 負責） | [`T10-輔助R4-遠端媒體設定.md`](T10-輔助R4-遠端媒體設定.md) | ✅ 主機端完成 |

## 第二次測試

上次的問題、這次的改進和結果，整理在 [`第二次測試/README.md`](第二次測試/README.md)。

| 項目 | 文件 | 狀態 |
|---|---|---|
| 主機、硬碟、固定 IP 納入 CloudFormation | [`CloudFormation-主機匯入.md`](第二次測試/CloudFormation-主機匯入.md) | ✅ |
| 事故處理手冊（主機、容器） | [`R2-事故處理手冊.md`](第二次測試/R2-事故處理手冊.md) | 指令待實測 |

## 設定檔

| 檔案 | 說明 |
|---|---|
| [`config/minetest.conf`](config/minetest.conf) | Luanti 伺服器設定：伺服器名稱、連接埠 30000、人數上限 30、玩家預設權限、Metrics 端點、材質下載位置 `remote_media`（T10，R4 的 S3 桶） |
| [`config/luanti-import.yaml`](config/luanti-import.yaml) | CloudFormation 範本：現有主機、硬碟和固定 IP 的設定，堆疊 `r2-luanti-host` 使用 |
| [`config/user-data-boot.txt`](config/user-data-boot.txt) | 開機腳本（User Data）：每次開機檢查主機和存檔，再啟動遊戲，說明見 [T04](T04-開機自動上線.md) |
| [`config/luanti-autostart.sh`](config/luanti-autostart.sh)、[`.service`](config/luanti-autostart.service)、[`.timer`](config/luanti-autostart.timer) | 每分鐘檢查一次，容器或 Docker 停了就啟動 |

<!-- 24in -->
