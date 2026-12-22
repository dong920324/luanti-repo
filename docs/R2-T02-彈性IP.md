# R2｜T02 固定 IP（Elastic IP）

> 負責 R2 主機工程師．區域 雪梨 `ap-southeast-2`．驗收日期 2026-12-21

## 任務要求

EC2 停機再開後，玩家仍能使用原本的 IP 和連接埠進入遊戲。

## 彈性 IP 設定

| 欄位 | 設定 |
|---|---|
| EC2 執行個體 | `luanti-server`（`t3.micro`） |
| 公有 IPv4 | `13.55.*.*` |
| 彈性 IP | `13.55.*.*` |
| 遊戲連接埠 | UDP 30000 |

公開文件遮蔽 IP 後兩段。驗收時以 AWS 主控台顯示的完整位址比對。

## 驗收方式

1. 在 EC2「執行個體」選取 `luanti-server`，記下公有 IPv4，確認與彈性 IP 相同。
2. 與 R1 約定停機時段，執行 Stop → Start，等主機狀態檢查通過。
3. 請玩家沿用停機前的 IP 和連接埠重新連線，確認能進入世界。這次測試也一併驗收 [T03 開機自動上線](R2-T03-開機自動上線.md)。

## 驗收結果

- ✅ 已完成。EC2 的公有 IPv4 與彈性 IP 相同。
- ✅ R2 實測確認，停機再開後玩家用原 IP 重新連線成功。

[查看 EC2 位址綁定截圖](https://github.com/dong920324/luanti-repo/blob/67d2b635fd4db13a6ec3ae1bcdfdcce8643f814a/r2-host/evidence/T02-01-elastic-ip.png)

<!-- 24in -->
