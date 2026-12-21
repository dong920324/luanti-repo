# Luanti 維運賽｜R5 監控工程師準備文件

狀態：準備草案，尚未部署、未通過實機驗收。日期：2026-12-21。
適用於七人組，R5 與 R6 分開。

## 實際題目與驗收

| 任務 | 要做的事 | 驗收 |
|---|---|---|
| T12 | CloudWatch Agent 收集記憶體、硬碟及 Luanti 內建在線人數 | CloudWatch 實際顯示三種指標 |
| T13 | Dashboard 顯示在線人數、CPU、記憶體、硬碟、玩家加入次數 | 老師開儀表板可辨識五種數據 |
| T14 | 停擺告警加 SNS 寄信給全組 | 停止主機後幾分鐘內實際收到信 |
| T15 | 記憶體使用率告警 | 老師授權的記憶體演練使告警響起 |

## 開始前的交接

- R1：確認同組 AWS Region、組員代號、告警命名規則、七位組員收信信箱（私下提供）、預算；事故時 R5 回報給 R1。
- R2：確認 EC2 Instance ID、Linux 發行版/架構、指定 Luanti 容器版本、容器名稱、掛載點（尤其世界存檔所在的主機檔案系統）、內建 metrics 端點與真實在線人數 metric 名稱；協調容器環境設定，不自行改容器。
- R3：依 T06 使用 SSM Session Manager，不另開 SSH；確認 metrics 只需主機本機可存取，外部安全群組原則只有 UDP 30000。
- R4：確認現有 EC2 instance role 與備份桶權限；與 R2、R6 協調增加必要監控權限，不能覆蓋備份或 SSM 政策。
- R6：共同使用一個 Agent，保留其 log 收集；提供 T17 玩家加入次數的 Namespace、MetricName、Dimensions、單位，Dashboard 統計用 Sum。加入次數不是在線人數。
- R7：競賽期間僅依老師授權演練，不自行演練。

## 本目錄（草案）

- cloudwatch-host.json：T12 主機記憶體/磁碟設定草案，預設只有根目錄，應換成實際存檔掛載點。
- prometheus.yaml.template / cloudwatch-prometheus.json.template：只抓 Luanti 真實在線人數的待填模板，採 Agent 的 Prometheus EMF 方式供一般 CloudWatch Metrics 使用；確認 Agent 版本、映像支援 Prometheus、端點及 metric 後才可合併。不支援時請老師確認替代方式，不改官方遊戲程式。
- preflight.sh：只讀主機環境檢查，等 R2 就緒、組長允許後透過 SSM 執行。
- operations.md：實作、告警、驗收、Git 交接步驟。

## Git 協作

已建立 r5-monitoring 分支。此目錄只存 R5 監控草案，請勿直接部署；不提交教師原檔、信箱、帳號資訊或憑證。待實際驗證後取得確認再提出 PR，由小組審查，不自行合併 main。


## 進度紀錄（2026-12-21）

- 監控目錄六份檔案已提交；兩份 JSON 可解析，模板佔位符與指標選擇已完成離線交叉檢查。
- YAML 正式 parser、Bash 語法及 AWS Agent 實機驗證仍待完成，不可直接部署。
- 已收到小組環境交接；需在 AWS 正確帳號及區域核對實際主機、SSM、Agent 和 IAM。
- T12～T15：待實機檢查、成本確認及驗收，目前未宣告完成。
- 不建立重複資源；新增費用須先批准。與 R6 協調共用 Agent，課後由組長協調清理。
- 此分支不自行合併 main。
