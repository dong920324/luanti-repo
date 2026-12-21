# Luanti 維運賽｜R5 監控工程師

更新：2026-12-22（台灣時間）。**唯讀實機檢查完成，尚未部署／驗收。**

## 任務與實際進度

| 任務 | 老師要求 | 現況 |
|---|---|---|
| T12 | Agent 收集記憶體、硬碟、在線人數 | SSM 實測完成；Agent 未安裝；已驗證世界存檔位於根檔案系統及真實玩家 gauge；尚未發布 CloudWatch |
| T13 | Dashboard 五項：在線、CPU、記憶體、硬碟、加入次數 | 離線 JSON 模板已準備；待實際 CloudWatch 維度／R6 加入指標 |
| T14 | 停擺告警及 SNS 通知全組 | 候選心跳告警模板；未建立 SNS 或 Alarm，未停機測試 |
| T15 | 記憶體告警 | 80% 為候選門檻，須觀察基線及取得授權；未部署、未壓測 |

## 已知環境與部署阻礙（不公開帳號、IP、SNS 信箱）

- Sydney，Amazon Linux 2023，現有 Luanti Docker 容器、UDP 遊戲端口。
- SSM Agent 在線；已完成唯讀會話並正常退出。S3/CloudWatch 會話日誌未啟用。
- 世界目錄的實際 filesystem mount 為 `/`，CloudWatch 主機設定已符合。
- 容器內 HTTP `127.0.0.1:30000/metrics` 可回傳 `minetest_core_player_number` gauge；TCP 沒有對宿主機發布，不能直接把容器內地址當成宿主機 scrape target。
- EC2 role 已附掛；主機角色的 IAM ListAttachedRolePolicies / ListRolePolicies 實測 AccessDenied。這不證明 CloudWatch 寫入被拒，仍需由權限管理者確認。未嘗試 PutMetricData。
- R2：協調宿主機可讀且僅限本機的 relay/映射方案；不對外開放 metrics，也不擅自重建容器。
- R6：確認既有／計畫中的 logs 配置及 T17 加入次數 Namespace、MetricName、Dimensions、Unit；共享同一 Agent。R4／R1 按需確認監控權限與費用、SNS 通知收件人。

## 監控檔案
- `cloudwatch-host.json`：60 秒主機記憶體、根磁碟；不新增高頻監控。
- `cloudwatch-prometheus.json.template`、`prometheus.yaml.template`：已填實測在線 gauge 名稱。保留尚未確認的 host-only port 和 logs group。
- `preflight.sh`：唯讀檢查腳本；只執行於授權主機。
- `dashboard.json.template`：五個 metric widget，CPU 300 秒，其他 60 秒。替換所有佔位符；R6 維度和 disk 維度須按實際 ListMetrics 調整（包含是否存在 device、fstype、path 等）。
- `alarms.json.template`：兩個候選 PutMetricAlarm 參數物件（陣列，不能直接當作單一 CLI 請求）。只有通知，不能停止或重啟主機；先確認門檻、SNS、指標完整維度、費用及授權。
- `operations.md`：部署與驗收手冊；以末段 12/22 更新優先。

## 安全與費用
先確認 AWS 可用免費額度與區域費率；可能收費的部署須先得同意。只採集必要資料，不改共用資源、不覆蓋 R6 的 logs、不自行停共用主機；壓力測試與停機測試只在組長和老師授權後執行。任何模板含佔位符都不得部署。所有指標及告警尚未驗收；保留真實證據。
GitHub 僅更新 r5-monitoring，組長合併 main。

## 2026-12-22 驗證補記
- 四份 JSON／JSON template 皆通過本機 JSON parser。
- 更新的 preflight.sh 原始內容經授權 EC2 的 bash -n 以 stdin 驗證，BASH_SYNTAX_EXIT=0；沒有執行腳本或寫入主機。
- Prometheus YAML template 以主機既有 PyYAML safe_load 從 stdin 解析成功，並用 assert 驗證 selector；本機埠仍為佔位符，尚未通過 Prometheus/Agent schema 或實際 scrape 驗收。
- 兩次 SSM 會話均已退出並確認 terminated。未新增 AWS 資源。
