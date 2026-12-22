# R5 第二階段｜實機查核及待驗收紀錄

2026-12-22 13:14–13:19（UTC+8），Sydney，既有 Luanti EC2。

## 已觀察的回傳

| 查核項目 | 結果 |
|---|---|
| EC2 curl 本機 Metrics | minetest_core_player_number 2 |
| CloudWatch Agent | 1.300075.0；running / configured |
| Agent 配置驗證 | first phase succeeded；second phase succeeded |
| 共享設定 | R5 原主機與 R6 原日誌檔 SHA256 前後一致 |
| Prometheus 設定 | 獨立 r5-prometheus.json / r5-prometheus.yaml，原配置均存在 |
| 遊戲容器 | 部署前後持續運行；TCP Metrics 只綁定 127.0.0.1 |
| 新增 EMF 群組 | luanti-r5-prometheus，7 天保留 |
| CloudWatch 在線指標 | 13:14、13:15、13:16 均為 Count 2 |
| Dashboard | put-dashboard 回傳 DashboardValidationMessages=[]；get-dashboard 核對 5 圖並在主控台開啟 |
| 告警 | luanti-memory-high OK；主控台最終顯示 3 個告警 OK、0 ALARM、0 INSUFFICIENT_DATA（含團隊既有稽核告警） |
| SNS | luanti-alarms；查核訂閱 0，未發送信件 |
| SSM | 已退出會話 |

以上是部署操作及 AWS CLI/主控台輸出整理，不是重造畫面。真實量測值詳見 README；不把公開文件中的遮蔽值帶入 AWS 執行。

## 驗收清單（尚未執行）

- [ ] 一位玩家登入後退出，觀察在線 gauge 合理變化，請 R6 核對 PlayerJoins。
- [ ] 由 R1 協調全組的 SNS 訂閱並請收件人自行確認。
- [ ] 由老師 / R1 授權停機測試，記錄首次告警、實際收信、服務復原與告警恢復時間。
- [ ] 由老師 / R1 授權記憶體演練，記錄 >=80% 觸發、通知、復原時間。
- [ ] 收集對應的原始驗收截圖，先遮蔽帳號、主機識別碼、公網 IP 及收件者。
- [ ] R6 核對新日誌持續收集。

不得填造假的事故時間、告警、收信或復原結果。R5 負責發現、通知與證據記錄，R1 指揮，R2 修復主機，R3/R4/R6 分別處理各自任務。
