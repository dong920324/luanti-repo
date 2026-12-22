# R3｜T20 VPC Flow Logs 與 E6 查詢

> 負責：R3 網路工程師．對應事故：E6 一群人來鬧場

## 任務要求

開啟 Flow Logs，查得出鬧場連線的來源 IP。

## Flow Logs 設定

| 欄位 | 設定 |
|---|---|
| 名稱 | `luanti-flowlogs` |
| 套用在 | 預設 VPC `vpc-068fe21c568dac22d` |
| 篩選條件 | 全部（接受＋拒絕） |
| 最大彙總間隔 | 1 分鐘 |
| 目的地 | CloudWatch Logs |
| 日誌群組 | `luanti-vpc-flowlogs`（保留 1 週） |
| 日誌格式 | AWS 預設格式 |
| 標籤 | 流程日誌與日誌群組皆為 `Project = luanti-game`、`Owner = R3` |

## E6 查詢：找出鬧場的來源 IP

CloudWatch → **Logs Insights** → 日誌群組選 `luanti-vpc-flowlogs`

已存成 **`E6-find-attack-IP`**（右側「已儲存的查詢」可直接點開）：

```
fields @timestamp, srcAddr, dstPort
| filter dstPort = 30000
| stats count(*) as hits by srcAddr
| sort hits desc
| limit 20
```

- `hits` 是連線次數，次數最多的 IP 排最上面。
- Logs Insights 的欄位別名**不能用中文**，否則會出現 `MalformedQueryException`。

## 驗收方式

1. 請一位組員用客戶端連一次遊戲
2. 等 2～3 分鐘，執行 `E6-find-attack-IP`
3. `srcAddr` 欄位看得到該組員的 IP，即為通過

## 驗收結果

- ✅ Flow Logs 已建立，日誌群組有資料寫入
- ✅ E6 查詢已儲存
- ✅ 實測（12/22）：時間範圍 3 小時，查到 4 個來源 IP 連線 UDP 30000，最多一個 21 次
- ✅ 已貼標籤

> 主機在 Flow Logs 裡顯示的是私有 IP（`172.31.x.x`），不是彈性 IP，這是正常的。E6 只需要看 `srcAddr`。

## 費用

按寫入量收費，暖身課約幾分錢美金。課程結束後：

1. 先刪流程日誌 `luanti-flowlogs`
2. 再刪日誌群組 `luanti-vpc-flowlogs`
