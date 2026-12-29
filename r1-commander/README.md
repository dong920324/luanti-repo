# R1 值班指揮：自動化

| 檔案 | 用途 | 會不會改到 AWS |
|---|---|---|
| `check.sh` | 測試前一次檢查主機、防火牆、備份、告警、AWS Config、堆疊、預算 | 不會，只查詢 |
| `budget.yaml` | 用 CloudFormation 建立每月預算和三個 Email 告警 | 會，新增一個預算 |

## 測試前檢查

現在的問題：以前要開好幾個 AWS 頁面，一項一項看。
改善後：一個指令列出全部結果，有問題的項目會標「注意」並寫出找誰。

在 AWS CloudShell 上傳 `check.sh` 後執行：

```bash
bash check.sh
```

這個檢查只看 AWS 上的設定。遊戲能不能連進去，還是要用遊戲實際連一次。

## 預算範本

目前的預算 `My Monthly Cost Budget` 是手動建立的，範本會另外建一個，名稱不能相同。
部署前先確認要不要保留兩個，否則會收到兩份告警。

```bash
read -rp "告警 Email：" EMAIL
aws cloudformation deploy --stack-name r1-budget --template-file budget.yaml \
  --parameter-overrides AlertEmail="$EMAIL" --no-execute-changeset
```

`--no-execute-changeset` 只產生變更集，不會真的建立。看過內容沒問題，再拿掉這個參數執行一次。

## 狀態

- [x] `check.sh` 在 CloudShell 實際跑過（2026-12-29，[截圖](evidence/check-2026-12-29.jpg)）：主機停機中，抓到 5 項要注意
- [ ] `budget.yaml` 在 AWS 驗證過
