# Luanti 維運賽｜R5 監控工程師

更新：2026-12-22（台灣時間）。第一階段正式部署已完成，尚未完成全部驗收。

## 任務與實際進度

| 任務 | 老師要求 | 現況 |
|---|---|---|
| T12 | 記憶體、硬碟、在線人數 | Agent 1.300075.0 已安裝、configured/running；CloudWatch 已收到記憶體與根磁碟的 60 秒指標；在線人數僅完成容器內實測，尚未上傳 |
| T13 | Dashboard 五項 | 已實測主機兩項指標；正式 Dashboard 待費用同意與 R6 T17 指標 |
| T14 | 停擺告警及 SNS | Standard Topic luanti-alarms 已建立；訂閱 0；告警及通知測試待確認，未停機 |
| T15 | 記憶體告警 | 80% 為候選門檻，待觀察基線及費用授權；未建立告警、未壓測 |

## 第一階段實機證據（2026-12-22）
- EC2 正常運行，狀態檢查 3/3 通過。世界目錄與根檔案系統同一掛載點 /，20 GiB。
- 官方 Amazon Linux 套件安裝成功；設定驗證兩階段通過，Agent 於 11:05:33 台灣時間啟動。
- CWAgent 命名空間：mem_used_percent（InstanceId）；disk_used_percent（InstanceId、path=/、fstype=xfs），實際圖表有兩個資料點，約 37% 與 12%。disk drop_device=true 避免裝置名稱變動造成重複 time series。
- R4 的 CloudWatchAgentServerPolicy 已附加，實際成功傳送指標；沒有改 IAM。
- Luanti 容器持續運行（部署前後均 Up 12 hours），R4 backup timer 仍有下一次執行時間。SSM 已退出並確認 terminated。
- 容器內 http://127.0.0.1:30000/metrics 實測 minetest_core_player_number=0；未開放 TCP 或重啟容器。宿主機安全 scrape 方式待確認。
- SNS 主題 luanti-alarms 已建立，未訂閱信箱、未發測試通知；不公開帳號或 ARN。

## R6 交接
可開始共享現有 Agent，請使用 append-config 加入獨立日誌設定，勿使用 fetch-config 覆蓋 R5。R5 的實際設定檔為 /opt/aws/amazon-cloudwatch-agent/etc/r5-host.json。請回報 T17 的 Namespace、MetricName、Dimensions、Unit，並協調共用 SNS luanti-alarms。全組訂閱尚待收件人確認。

## 監控檔案與後續工作
- cloudwatch-host.json：60 秒記憶體及根磁碟；實機設定另加入 disk.drop_device=true。
- cloudwatch-prometheus.json.template、prometheus.yaml.template：已填實測 gauge，host-only port 與 log group 仍待確認。
- preflight.sh：唯讀檢查腳本，bash -n 已通過。
- dashboard.json.template：五項 widget 模板，CPU 300 秒；替換佔位符，按實測 disk 維度調整。
- alarms.json.template：候選參數陣列，不可直接當作單一 CLI 請求；僅 SNS 通知，不得停止或重啟主機。
- operations.md：部署與驗收歷史手冊，以本頁最新狀態為準。
- 先前四份 JSON 通過 parser，YAML 經 PyYAML safe_load 通過；Prometheus 尚未通過實際 scrape 驗收。

## 安全與費用
第一階段費用已經使用者確認，僅兩項標準頻率指標及 Standard SNS Topic，不新增主機或其他基礎設施。後續 Dashboard、Alarm、在線指標可能持續收費，須先估價及取得同意；不得公開 metrics、覆蓋 R6 日誌或修改 R4 備份。壓力及停機測試需組長與老師授權。GitHub 僅更新 r5-monitoring，main 由組長合併。
