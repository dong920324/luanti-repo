# R5 正式實作手冊（待確認後執行）

## 0. 先確認環境
以課堂指定區域、共同專案、實際 EC2 為準；先讀 README 交接項目。請 R2 用官方原版且具內建 Prometheus 指標的老師指定映像。沒有確認前不部署設定。請 R1 確認費用與通知接收者，若未確認則僅保留草稿。

## 1. T12：CloudWatch Agent
1. 用 Session Manager 連該組主機；執行 preflight.sh，確認 Linux 及 mount。
2. 如已有 Agent，先由 R6/R2 備份其現有設定（包括 Logs 部分），不要重裝或覆蓋。若尚未安裝且得到同意，使用 AWS 官方對應 OS 套件；Amazon Linux 2/2023 可用 sudo yum install amazon-cloudwatch-agent，其他 Linux 依下方官方文件選擇對應套件並驗證簽章。
3. 向 R2/R4 確認主機 IAM role 具必要的 CloudWatch 發佈及日誌權限（課堂參考 CloudWatchAgentServerPolicy）。不要放 Access Key、不要新建不必要角色、不要替換原 S3/SSM 權限。
4. 將 cloudwatch-host.json 的 disk.resources 改為世界存檔所在實際掛載點；如果就是根目錄則維持 /。與 R6 先合併 JSON，保留 logs 及 metrics，不能直接覆蓋已部署配置。
5. 與 R2 確認 Luanti 原版實際 metrics listener。主機本機端點使用 curl --fail --silent --show-error http://127.0.0.1:<已確認本機埠>/metrics 讀取；用玩家進出實測，確認真實在線 gauge 名稱及數值變化（不可將玩家總加入次數當在線人數）。容器內與主機 loopback 不同，需 R2 正確映射埠，不公開 TCP metrics 端點。
6. 先將兩個 .template 的所有佔位符換成實際值，核對 metric 原名為合法 Prometheus 名稱，YAML/JSON 語法及 Agent 版本支援 EMF，確認規則只選在線人數，不送其他無關 metrics；將 YAML 放至 /opt/aws/amazon-cloudwatch-agent/etc/prometheus.yaml。將 JSON 的 logs.metrics_collected.prometheus 合併進共同設定，不能用局部 JSON 覆蓋別人的 logs。
7. 經組長許可且共同完整設定置於 /path/to/approved-cwagent.json 後，才執行：
   sudo /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -s -c file:/path/to/approved-cwagent.json
   sudo /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a status
   sudo tail -n 50 /opt/aws/amazon-cloudwatch-agent/logs/amazon-cloudwatch-agent.log
8. CloudWatch > Metrics 找該 instance 的 mem_used_percent、disk_used_percent，以及 Luanti/Monitoring 的實際在線 gauge；確認有時間戳及真實玩家變化。沒有數值不能當作完成。記錄真實 dimensions，供 Alarm 和 Dashboard 使用。

## 2. T13：Dashboard
建議名稱 luanti-monitoring（組長確認後）。在相同 Region 選正確指標，五張小圖即可：
|圖|指標來源|統計|
|---|---|---|
|在線人數|Luanti 內建 gauge，EMF Namespace Luanti/Monitoring（待實測）|Average 或最新資料點，勿用 Sum|
|CPU|AWS/EC2 CPUUtilization，InstanceId|Average|
|記憶體|CWAgent mem_used_percent，正確 InstanceId|Average|
|硬碟|CWAgent disk_used_percent，正確存檔掛載點、InstanceId 與完整 dimensions|Average|
|玩家加入次數|R6 T17 Logs metric filter（確認 namespace、metric、dimensions）|Sum|

時間視窗及期間依實測調整；優先標準 60 秒 Agent 指標。CPU 原生 EC2 basic monitoring 一般 5 分鐘，勿未批准啟用額外詳細監控。用一位玩家連線再離線，核對在線變動及加入次數增加。

## 3. T14、T15：告警（候選方案，非老師指定數值）
1. R1 確認後在 SNS 建 Standard Topic（建議 luanti-alarms），全組各建立 Email 訂閱並本人確認。不要在公開 GitHub 保存信箱或 ARN；若現有同組 topic，與 R1/R6 共用。
2. T14 EC2 停擺：使用已正常連續送出的 CWAgent mem_used_percent 作為主機 heartbeat；建議 threshold > 100、60s、連續 2/2，missing data = breaching，只有 SNS 通知動作（不設定自動停止/重啟/復原）。健康資料不超過100%，停止回報時告警；也可能是 Agent 或連線故障。這能針對題目 EC2 停機，不能保證單獨遊戲容器故障也能檢出。CloudWatch 評估舊資料可能拖延，須實測幾分鐘內收到全組通知；若不符合要求，與老師討論合適的服務停擺指標。不要只用 EC2 StatusCheckFailed 或 CPU 過低當作停機證據。
3. T15：同一記憶體指標，候選 threshold >= 80%、60s、2/2，missing data = notBreaching；數值要與老師、主機基線及壓力文件的實際行為確認，不能因缺值誤判為記憶體爆滿。ALARM 通知同 SNS topic。
4. 驗收前告警需有健康數據，狀態 OK；與 R1/R2 約定何時測試。只使用老師指定的授權演練；R5 不自行停止主機或製造壓力。收到告警後通知 R1，R2 處理，R5 觀察指標及告警回復。

## 4. 留證及費用
- T12 截圖三種指標；T13 儀表板可辨識五種指標；T14 停機後 ALARM、全組確認收到信的時間；T15 記憶體告警 ALARM 與恢復時刻。
- E1/E2 記錄 24 小時制發現/恢復時間交 R1，事故發生時間以授權演練紀錄為準。不得造假，未測保持待驗證。
- Agent 自訂 metrics、EMF 日誌、Dashboard、alarms、SNS 都可能產生費用；維持必要五種視圖及兩項告警，只抓必要 metric，避免高基數 labels；由 R1 確認預算及課後清理，依老師要求 EC2 關機及刪除事故角色。共用資源不可自行刪除。
- 截圖遮蔽信箱、帳號 ID 與其他敏感資訊，不將老師個人版講義推送至公共倉庫。

## 5. Git（先確認命名規則與可連線）
# GitHub 已存在 r5-monitoring；網路恢復後在 AWS 資料夾下執行，勿另建分支：
git clone --branch r5-monitoring https://github.com/dong920324/luanti-repo.git
cd luanti-repo
git branch -vv
git status
git log --oneline -5
# 核對既有 monitoring/README.md，勿以本機版直接覆蓋公開版。
# 只複製經審查、無敏感資料、組長同意的 R5 檔案。
# 驗證 git status / git diff / git add 指定檔案 / git commit。
# 未獲同意前不推送、不發 PR、不合併。

## 參考
- 老師分組任務表：任務清單 A17:H20、A21:H22、事故劇本 A5:H6、角色分工 A9:H10。
- 個人用 AWS 主控台課程講義第七、八章：SNS、Alarm 與 Agent 的操作概念；網站範例的 nginx、HTTP 金絲雀及 course-site 資源不直接套用到 Luanti。
- AWS Agent 範例：https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/create-cloudwatch-agent-configuration-file-examples.html
- EC2 Prometheus 方式：https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch-Agent-PrometheusEC2.html
- Agent 官方套件：https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/download-CloudWatch-Agent-on-EC2-Instance-commandline-first.html
- 告警缺失資料：https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/alarms-and-missing-data.html
- Luanti 內建指標：https://docs.luanti.org/for-server-hosts/prometheus-metrics/


## 6. 正式部署的環境交接表（目前全為待確認）

|聯絡誰|需要回覆或提供|
|---|---|
|R1 組長|組員代號、同組 AWS Region、專案命名、預算與費用許可；SNS 通知全組辦法、允許上傳公開分支的範圍、老師指定演練方式|
|R2 主機工程師|Instance ID、Linux 發行版及架構、官方 Luanti 映像和版本、容器名稱、存檔主機掛載點、metrics endpoint/port、確認內建在線人數 gauge 是否存在|
|R3 網路工程師|SSM 已連線、允許本人用正確 IAM 身分登入；metrics 僅本機，不外開 TCP 或 SSH|
|R4 儲存備份工程師|EC2 現有 instance role、備份 S3 權限不被覆蓋、是否已具監控發佈和日誌所需權限；若需增加，請組長與老師確認 S3 最小權限不受影響|
|R6 紀錄稽核工程師|T16 logs 路徑/現有 Agent 設定；T17 加入事件 namespace、metric 名、dimensions、單位、確認實際事件字串；一起合併、驗證單一 Agent|
|R7|僅依老師授權時段演練；不需要提供任何攻擊時間或帳號給 R5|

收到回覆後記在私下工作紀錄，勿在公開倉庫填信箱、帳號、憑證、敏感主機資料。沒有取得上述必要資料，不套用 templates，不建立猜測 Region 的資源。

## 7. 主控台操作預演（不必先建立資源）

- T12：CloudWatch → Metrics → All metrics，辨識 AWS/EC2、CWAgent 和 Luanti 指標的 namespace、metric name、完整 dimensions。沒有實際值時留白。
- T13：CloudWatch → Dashboards → 共用 Dashboard → 加號 → Line/Number → Metrics，在 Browse 選已確認指標。依第 2 節分別建立五個 widget：在線玩家／CPU、記憶體／硬碟、玩家加入次數（Sum）。可選加 Alarm status，非老師必須。時間統一並檢查各圖標題、單位、InstanceId 或其他維度、採樣期間。
- T14/T15：待 R1 許可後，SNS 先建立或沿用 Standard Topic；Email 訂閱須每位組員確認。CloudWatch → Alarms → All alarms → Create alarm → Select metric，依第 3 節選正確心跳／記憶體指標、門檻、period、缺失資料與 SNS 動作。只通知，不自動對主機執行操作。
- 停擺與記憶體兩項告警均須先觀察正常資料與 OK 狀態。T14 的缺值可能也是 Agent/網路故障，不能僅憑告警確診 EC2 停機；若缺值評估延誤，請老師確認改法。
- 教師指定原版 Luanti 映像若沒有 Prometheus 編譯支援，先問老師，不能自行重新編譯或更換指定版本；配置監聽埠也應由 R2 確認。官方說明：https://docs.luanti.org/for-server-hosts/prometheus-metrics/

## 8. 驗收及留證清單（均未實測）

|任務|必須驗證|應保留的證據|結果|
|---|---|---|---|
|T12|記憶體、實際存檔磁碟、在線人數皆有真實值；一名玩家進出時在線數有合理變化|三個指標圖、Agent status、時間與維度|待驗證|
|T13|五項指標全可讀；玩家加入次數與在線人數是不同指標|完整 Dashboard、時間範圍、加入一次後的變化|待驗證|
|T14|健康時 OK；老師授權停機後數分鐘內 ALARM 且全組實收信，恢復後 OK|告警歷史、通知收件時間、恢復證明；不公開個資|待驗證|
|T15|老師授權記憶體演練時 ALARM、通知 R1，R2 處理後恢復|記憶體圖、Alarm history、通知及恢復時間|待驗證|

### R5 給 R1 的事故紀錄（使用 24 小時制，不能填猜測值）
|事故|發現時間/方式|告警名稱與狀態|通知 R1 時間|R2 確認恢復時間|證據/備註|
|---|---|---|---|---|---|
|E1|待實測|待實測|待實測|待實測|待實測|
|E2|待實測|待實測|待實測|待實測|待實測|

事件發生/動手時間由授權演練紀錄核對，R1 填老師計分表與事後報告；不得提前索取對手演練時間。各任務的完成時間僅在老師規定的驗收達成後才填。課後確認告警、SNS、Dashboard、日誌保留等共同資源是否保留，由 R1 協調；課堂規定 EC2 關機及移除事故角色由指定負責人執行。

## 9. 本機檢查紀錄（2026-12-21）
- 已重新對照老師 xlsx 中 T12～T15、角色分工及 E1/E2、計分表，要求一致。
- 兩份 JSON parser 成功；全部三種佔位符用測試值替換後，JSON 仍有效，JSON/YAML 的在線數 selector 相符。這是離線文字檢測，不表示 Prometheus schema 或 Agent 實機通過。
- AWS 官方主機與 Prometheus 配置範例支持目前採用的欄位結構；尚缺實際 Agent 版本、環境和完整合併配置驗證。Linux 檢查腳本只讀取資訊，尚無法執行 bash -n；WSL 未安裝，現有 Git Bash 執行受限。YAML parser 缺少，不安裝新工具、不偽造驗證結果。
- 在授權 Linux 環境可先 `bash -n preflight.sh`；若 R2 已有 promtool，對替換全部真實值後的 prometheus.yaml 執行 `promtool check config prometheus.yaml`。若沒有工具，協調 R2/老師使用現有可信工具驗證；勿把未驗證模板部署。Agent 完整配置以實際 Agent status、驗證資訊與 Metrics 數據驗收。
- GitHub 已確認遠端分支包含一份 README，命令列 DNS 受限。其餘五份本機草案等待允許上傳，不自行改 main。

## 10. 實機唯讀更新（2026-12-22 台灣時間；優先於舊規劃）

- SSM 已成功進入、完成檢查並 exit，會話已終止；沒有停止主機。會話 CloudWatch/S3 記錄及 KMS 加密均未啟用。
- 世界目錄是根掛載點 /，XFS；確認維持 cloudwatch-host.json 中 disk.resources = ["/"]。
- Agent RPM 不存在、服務 inactive。取得部署費用及共用變更許可後，與 R6 共用一份合併設定，不重複安裝、不覆蓋日志。
- 容器內部 HTTP 127.0.0.1:30000/metrics 回傳 minetest_core_player_number gauge。TCP 沒有 published port；R2 必須協調容器內 loopback 到 host-only relay 的可行方式，單純映射 container port 未必能到達容器內 loopback。不可公開 TCP metrics。
- EC2 IAM role 的附加/內嵌政策唯讀查詢為 AccessDenied；由 R4/R1 有權管理者確認 CloudWatchAgentServerPolicy 或等效最小權限，無法從 IAM list 拒絕推斷 PutMetricData 權限。禁止為測試而發布付費指標。
- T13 dashboard.json.template：所有 __...__ 填入確認值，disk 維度以 CloudWatch Metrics 為準。R6 的 join metric 若包含維度，必須把實際 name/value 對附在 metrics array。不得以在線 gauge 替代累計加入次數。
- T14/T15 alarms.json.template 為離線候選，不做 API；先等健康連續資料。80% 不是老師確認值，缺值時記憶體告警不觸發；心跳 missing=breaching 能發現停止回報但也可能是 Agent/網路故障，實際延遲待正式驗收。
- 本次未建立 AWS 資源、未修改配置；已知費用可能包括現有 EC2、EBS、EIP、logs 等。免費用量及 Sydney 最終費率未核實，正式部署前確認。
- Git 只在現有 r5-monitoring 上提交經過檢查的非敏感設定；不提交私下紀錄、實際帳號/收件資料或未遮蔽截圖，不推 main。

## 2026-12-22 驗證補記
- 四份 JSON／JSON template 皆通過本機 JSON parser。
- 更新的 preflight.sh 原始內容經授權 EC2 的 bash -n 以 stdin 驗證，BASH_SYNTAX_EXIT=0；沒有執行腳本或寫入主機。
- Prometheus YAML template 以主機既有 PyYAML safe_load 從 stdin 解析成功，並用 assert 驗證 selector；本機埠仍為佔位符，尚未通過 Prometheus/Agent schema 或實際 scrape 驗收。
- 兩次 SSM 會話均已退出並確認 terminated。未新增 AWS 資源。

## 最新：2026-12-22 第二階段已正式部署（取代前述候選設定）
請以 README.md 與 R5-evidence.md 為實際進度依據。已驗證 Agent append-config 成功，既有 R5/R6 配置未覆蓋，三項 T12 指標與五項 Dashboard 均有實際資料。Prometheus host-only port 已確認 30000，新日誌保留 7 天。T14 改採在線 gauge 的缺值心跳（<0、2/2、missing=breaching），T15 80%、2/2、missing=notBreaching，兩項均僅 SNS 通知；正常狀態已確認。正式事故及全組收信尚待驗收，訂閱查核時 0。不得擅自停機、施壓或代組員訂閱。模板僅保留必要 InstanceId 與 SNS ARN 佔位符，不發布實際識別碼。
