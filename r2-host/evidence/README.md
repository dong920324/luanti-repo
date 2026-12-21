---
author: 24in
---

# R2 主機驗收回報

**2026-12-21｜Luanti 維運賽｜雪梨區域｜`luanti-server`**

依小組 [README](../../README.md) 的任務編號，R2 已完成固定 IP、開機自動上線設定及加密硬碟三項工作。T05 等待 R4 建立 S3 儲存貯體。

| 任務 | 狀態 | 核對結果 | 驗收截圖 |
|---|---|---|---|
| T02 固定 IP | ✅ 已完成 | EC2 的公有 IPv4 與 Elastic IP 相同。 | [查看 T02](T02-01-elastic-ip.png) |
| T03 開機自動上線 | ✅ 已完成 | Docker 已啟用開機啟動，容器重啟策略為 `unless-stopped`。 | [查看 T03](T03-01-auto-start.png) |
| T04 加密硬碟 | ✅ 已完成 | 20 GiB gp3 磁碟已加密、已連接。主機資料目錄為 `/opt/luanti/data`。 | [查看 T04](T04-01-ebs-encryption.png) |
| T05 資源標籤 | ⬜ 未完成 | EC2 和 EBS 已套用 `Project=luanti-game`，S3 尚未建立。 | [查看 T05](T05-01-resource-tags.png) |

## 主機與容器

- **主機**　`t3.micro`，截圖時執行中，3 項 EC2 狀態檢查皆通過。
- **版本**　以 `luantiserver --version` 確認執行版本為 Luanti 5.18.1。容器已連續運行 4 小時，UDP 30000 已映射。
- **資料**　以 `docker inspect` 確認主機的 `/opt/luanti/data` 掛載至容器的 `/var/lib/minetest`，遊戲、模組及設定各自掛載。

## 驗收紀錄與交接

**T02、T03 實測通過（R2 確認）**　EC2 完成 Stop → Start 後，無須手動啟動容器，玩家已用原本的 IP 重新連線。截圖記錄主機設定與容器運行狀態，重連結果由 R2 實測回報。

**T05 後續**　R4 建立 S3 儲存貯體後，由 R2 與 R4 核對標籤，確認可以用相同的 Project 值篩選三項資源，再補上 S3 截圖。

證據頁取自 AWS 主控台及終端機畫面。已省略敏感欄位，並遮蔽公網位址後兩段和資源識別碼。
