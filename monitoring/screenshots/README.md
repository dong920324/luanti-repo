# R5 驗收截圖（2026-12-22）

以下皆為 AWS 主控台當日實際畫面，僅裁切不相關畫面及以不透明色塊遮蔽 AWS 帳號、ARN、EC2 Instance ID、訂閱 ID、Email；圖表、告警條件與狀態未修改。時間軸使用 UTC（台灣時間 UTC+8）。

| 任務 | 截圖 | 查核結果 |
|---|---|---|
| T12 / T13 | [T12-T13-dashboard.png](T12-T13-dashboard.png) | 五項圖表有實際資料：在線人數、CPU、記憶體、根磁碟、玩家加入事件；記憶體標示 80% |
| T14 | [T14-heartbeat-alarm.png](T14-heartbeat-alarm.png) | 心跳告警 OK；60 秒、2/2，缺值視為 breaching；0 人不告警 |
| T15 | [T15-memory-alarm.png](T15-memory-alarm.png) | 記憶體告警 OK；>=80%，60 秒、2/2，缺值視為 not breaching |
| SNS | [SNS-subscriptions.png](SNS-subscriptions.png) | 已新增 7 筆 Email 訂閱；擷取時 3 筆已確認、4 筆待確認 |

## 驗收限制

本次只讀取主控台並補充截圖，未修改 AWS 資源、未停止遊戲、未壓測、未發布測試通知。全員確認訂閱後，依 R1 指示由 R6 執行收信測試；實際故障演練、告警觸發及復原證據另行驗收。
