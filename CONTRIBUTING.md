# GitHub 上傳規則（luanti-repo）

> 由 R1 值班指揮維護。有疑問請在群組 @R1。

## 1. 組員代號

| 代號 | 角色 | 成員 | 專屬分支 | 專屬資料夾 |
|---|---|---|---|---|
| R1 | 值班指揮（組長） | 10_蒲智東 | `r1-commander` | `docs/`、`README.md` |
| R2 | 主機工程師 | 23_杜潼 | `r2-host` | `r2-host/` |
| R3 | 網路工程師 | 03_駱佳妘 | `r3-network` | `r3-network/` |
| R4 | 儲存與備份工程師 | 20_陳彥茹 | `r4-backup` | `r4-backup/` |
| R5 | 監控工程師 | 15_徐子軒 | `r5-monitoring` | `r5-monitoring/` |
| R6 | 紀錄稽核工程師 | 04_李冠融 | `r6-audit` | `r6-audit/` |
| R7 | 攻擊手（紅隊） | 06_徐瑞佑 | `r7-redteam` | `r7-redteam/` |

> 已經建好的分支名稱如果不一樣，就沿用原本的，再告訴 R1 更新這張表。

## 2. 分支與合併

1. **不要直接推 `main`**。在自己的專屬分支上作業。
2. 完成一個任務就開 Pull Request 到 `main`，標題格式：`[R5][T12] CloudWatch Dashboard 設定`。
3. 由 **R1 審核並合併**。R1 自己的 PR，請任一組員看過再合併。
4. 只改自己的資料夾。要改別人的檔案或 README，請在 PR 裡說明，或請 R1 處理。

## 3. 資料夾內建議結構

```
rX-xxx/
├── README.md        # 本角色任務說明、操作步驟、交接重點
├── config/          # JSON / YAML / Bash 等設定與腳本
└── evidence/        # 驗收截圖，檔名：T12-01-dashboard.png
```

## 4. 命名規則

- 截圖：`T{任務編號}-{序號}-{內容}.png`，例：`T13-02-sns-confirmed.png`
- Commit 訊息：`[R5][T13] 新增 SNS 告警設定`
- AWS 資源名稱前綴：`luanti-`（例：`luanti-alarm-cpu`、`luanti-dashboard`）

## 5. 🔒 禁止上傳（Public Repo）

- AWS Access Key / Secret Key、密碼、`.pem` 金鑰
- 12 碼 AWS 帳號 ID、個人 Email、帳單明細（截圖請先遮蔽）
- 含上述內容的 ZIP 壓縮包（上傳前請先解開檢查）

不小心推上去了：**立刻告訴 R1**。只刪檔案不夠，Git 歷史還會留著。如果是 Access Key，要馬上在 IAM 停用並重發。

## 6. 共用 AWS 參數

| 項目 | 值 |
|---|---|
| 區域 | `ap-southeast-2`（雪梨） |
| 專案名稱 | `luanti-game` |
| EC2 | `luanti-server`（`i-0e20a6ad26072e203`） |
| 容器名稱 | `luanti-server` |
| 預算 | `My Monthly Cost Budget`：每月 US$30（告警：實際 > 85%、實際 > 100%、預測 > 100%），由 R1 管理 |
