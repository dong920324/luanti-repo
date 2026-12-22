# Luanti 維運賽｜R5 監控工程師

更新：2026-12-22（台灣時間）。T12～T15 **部署完成、正常狀態已確認，正式事故與收信驗收尚未進行**。本次只更新 R5，不修改 R2、R3、R4、R6 的資源或文件。

## 任務狀態

| 任務 | 已完成工作 | 待驗收 |
|---|---|---|
| T12 | CloudWatch Agent 1.300075.0；記憶體、根磁碟、實際在線人數均已送達 CloudWatch | 玩家進出時在線 gauge 變化 |
| T13 | Dashboard `luanti-r5-monitoring` 五圖已建立並實際開啟，API 無驗證錯誤 | 玩家加入事件與在線數對照 |
| T14 | `luanti-server-heartbeat` 已建立；正常狀態 OK；只通知 SNS | 全組訂閱、授權停機、收信時間及恢復 |
| T15 | `luanti-memory-high` 已建立；80% 門檻，正常狀態 OK | 授權記憶體演練、通知及恢復 |

## 實機數據（2026-12-22）

以下為部署當時 CloudWatch 查詢實測記錄，各指標時間不同，並非目前即時值。

| 台灣時間 | Namespace / Metric | 期間、統計 | 實測值 |
|---|---|---|---:|
| 13:16 | Luanti/Monitoring / minetest_core_player_number | 60s Average | 2 人 |
| 13:12 | AWS/EC2 / CPUUtilization | 300s Average | 3.3% |
| 13:15 | CWAgent / mem_used_percent | 60s Average | 39.46% |
| 13:15 | CWAgent / disk_used_percent | 60s Average | 11.84% |
| 13:04 | Luanti / PlayerJoins（R6） | 60s Sum | 1 次 |

在線數為當下人數；PlayerJoins 為每分鐘加入事件數，不可互相代替。13:14、13:15、13:16 三個連續在線指標均為 2；EC2 本機 curl 也取得同一 gauge。

## 架構與設定

- R2 已完成 host-only TCP 映射：`127.0.0.1:30000/metrics`；現有 UDP 遊戲連線不變。不公開監控 TCP、不新增 EC2 或 IAM 權限。
- 沿用同一 CloudWatch Agent，使用 append-config 加入獨立 Prometheus 配置，兩階段設定驗證成功。Agent 已重啟並確認 running/configured；既有 R5 主機與 R6 日誌配置 SHA256 前後相同，遊戲容器持續運行。
- EMF 日誌群組 `luanti-r5-prometheus`，保留 7 天；只採集在線人數 gauge，每 60 秒。維度 job=luanti、instance=127.0.0.1:30000。
- 根磁碟 path=/、fstype=xfs、InstanceId；drop_device=true；CPU 使用 EC2 原生 300 秒，R6 PlayerJoins 無維度。
- T14 正常值必須 >=0，以在線 gauge 心跳缺值告警（60 秒、2/2、missing=breaching）。零玩家為正常；故障可能是遊戲、主機、Agent 或監控連線，無法單靠告警確診原因。這取代早期 memory heartbeat 草案。
- T15 記憶體 >=80%（60 秒、2/2、missing=notBreaching）。兩項告警均使用既有 SNS Standard Topic luanti-alarms，僅通知，沒有自動停止、重啟或復原動作。
- SNS 訂閱數查核時為 0，未代組員訂閱、未發送測試信。實際遲延須用授權演練判斷。

## 文件

- [cloudwatch-host.json](cloudwatch-host.json)：正式主機監控配置。
- [cloudwatch-prometheus.json.template](cloudwatch-prometheus.json.template) 與 [prometheus.yaml.template](prometheus.yaml.template)：與已部署配置一致。
- [dashboard.json.template](dashboard.json.template)、[alarms.json.template](alarms.json.template)：以正式實際設定同步，保留 InstanceId、SNS ARN 佔位符；部署前必須替換，不直接將告警陣列當作一個 API 請求。
- [operations.md](operations.md)：歷史手冊及最新實作、驗收步驟，以本頁及末段最新紀錄優先。
- [preflight.sh](preflight.sh)：唯讀檢查腳本。
- [R5-evidence.md](R5-evidence.md)：實機查核摘要與驗收交接清單（文字證據，非模擬截圖）。

## 團隊交接

- R1：審核並合併 PR；協調 SNS 全組收件人及授權測試時段。
- R2：Metrics 已可讀且確認容器未停止。經 R1 / 老師授權後配合測試。
- R4：已回報自動備份恢復；R5 未改動備份設定。
- R6：PlayerJoins 已串接；原日誌設定保留，請確認後續新增日誌與加入事件。共享 Agent 不可用 fetch-config 覆蓋既有設定。
- 費用以實際 AWS 帳單為準，未保證免費；課後由 R1 協調清理。禁止公開帳號、實際 EC2 ID、公網 IP、憑證與組員信箱。

目前只提交 R5 階段成果，不宣稱事故、信件或復原驗收已完成；由 R1 審核 main。
