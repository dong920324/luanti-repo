# R3 網路工程師（r3-network）

本資料夾放 R3 的任務說明、設定與驗收證據。

| 任務 | 文件 |
|---|---|
| T06 安全群組與 Session Manager | [`T06-安全群組與SessionManager.md`](T06-安全群組與SessionManager.md) |
| T20 VPC Flow Logs 與 E6 查詢 | [`T20-FlowLogs與E6查詢.md`](T20-FlowLogs與E6查詢.md) |
| T21 NACL 封鎖 IP 段 | [`T21-NACL封鎖演練.md`](T21-NACL封鎖演練.md) |
| E3、E6 事故處理 | [`E3-E6-事故處理手冊.md`](E3-E6-事故處理手冊.md) |
| 設定檔 | [`config/`](config/) |
| 驗收截圖 | [`evidence/`](evidence/) |

---

# 工作紀錄與交接

> 負責：R3 網路工程師．表上一律寫組員代號，不寫姓名．AWS 帳號 ID 不列出

## 進度總覽

| 項目 | 進度 |
|---|---|
| 確認 R3 負責的 T06、T20、T21 任務 | ✅ |
| 確認費用：沒有 NAT 閘道、沒有 VPC 端點 | ✅ |
| T06 安全群組 `luanti-game-sg` | ✅ |
| 修復傳出規則：補上 HTTPS 443 | ✅ |
| T06 Session Manager 登入測試 | ✅ |
| T20 Flow Logs | ✅ |
| E6 查詢 `E6-find-attack-IP` 與實測 | ✅ |
| T21 NACL 封鎖演練與清除 | ✅ |
| 清除試建的新 VPC、新主機、多餘安全群組 | ✅ |
| 標籤 `Project = luanti-game`、`Owner = R3` | ✅ |
| 確認 R2 容器重建後網路設定未受影響 | ✅ |
| 上傳 GitHub `r3-network` 分支並開 PR | ✅ |

## 過程紀錄

| 時間（約） | 事件 |
|---|---|
| 12/21 18:30 | 建立 `luanti-game-sg`；主機原本用精靈自動建的 `luanti-sg`，後換成 `luanti-game-sg` 並刪除 `luanti-sg` |
| 12/21 19:10 | 建立 Flow Logs 與 E6 查詢 |
| 12/21 19:25 | 完成 NACL 演練 |
| 12/21 19:35 | Session Manager 驗收成功 |
| 12/21 20:00～21:00 | 試建自訂 VPC `luanti-vpc` 並試開新主機；新主機的 Luanti 容器缺少 `--gameid` 而無法啟動 |
| 12/21 20:08 | 舊主機 Session Manager 離線：`luanti-game-sg` 傳出規則被改成只剩 UDP 30000 |
| 12/21 21:30 | 組內決定**維持預設 VPC**；刪除新主機與新 VPC，在預設 VPC 重建 Flow Logs |
| 12/21 21:45 | 傳出規則補上 HTTPS 443，Session Manager 恢復在線 |
| 12/22 12:05 | 三個資源補上標籤 `Project = luanti-game`、`Owner = R3` |
| 12/22 12:40 | R2 重建 Luanti 容器（Metrics 端點 `127.0.0.1:30000/metrics`）；確認安全群組、NACL、Flow Logs 不受影響 |
| 12/22 12:50 | E6 查詢實測成功，查到 4 個來源 IP |

> 時間依當天紀錄推估，以主控台與 CloudTrail 為準。

## 費用

| 資源 | 費用 |
|---|---|
| 安全群組、NACL、Session Manager | 免費 |
| Logs Insights 已儲存的查詢 | 儲存免費；執行一次掃描約數十 KB，費用遠低於 1 分錢美金 |
| Flow Logs ＋ 日誌群組 | 約幾分錢美金 |

課程結束後：先刪 `luanti-flowlogs`，再刪 `luanti-vpc-flowlogs`。

## 其他組員依賴 R3 的設定

`luanti-game-sg` 的傳出規則 **HTTPS 443** 是以下功能的前提，**請勿刪除**：

| 組員 | 功能 |
|---|---|
| R3 | Session Manager |
| R4 | 備份上傳 S3 |
| R5 | CloudWatch Agent 傳送指標 |
| R6 | CloudWatch Agent 傳送日誌 |

## 交接與待確認

| 給誰 | 事項 |
|---|---|
| R1 | 確認老師的暖身標籤是否就是 `Project = luanti-game` |
| R5 | 將 R3 加入 SNS `luanti-alarms` 通知名單 |
| R6 | 確認 `luanti-alarm-sg-change` 有監看 `luanti-game-sg`（`sg-0842e796fe56feb87`）；用 CloudTrail 事件歷史記錄查 12/21 20:08 傳出規則的修改者 |
| R6 | 安排 E3 聯合計時演練（告警 → R3 恢復） |
| 全組 | 修改安全群組、NACL 或開放新連接埠前，請先通知 R3 |
