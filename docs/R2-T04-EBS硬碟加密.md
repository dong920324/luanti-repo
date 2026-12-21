# R2｜T04 EBS 硬碟加密

> 負責 R2 主機工程師．區域 雪梨 `ap-southeast-2`．驗收日期 2026-12-21

## 任務要求

確認 Luanti 主機使用已加密的 gp3 磁碟區，並記錄遊戲資料在主機與容器內的對應位置。

## EBS 磁碟與容器掛載設定

| 項目 | 實際設定 |
|---|---|
| 磁碟區名稱 | `luanti-server-ebs` |
| 連接的執行個體 | `luanti-server` |
| 裝置名稱 | `/dev/xvda` |
| 類型與容量 | gp3，20 GiB |
| 已加密 | 是 |
| 主機資料目錄 | `/opt/luanti/data` |
| 容器資料目錄 | `/var/lib/minetest` |

## 驗收方式

1. 在 EC2「執行個體」選取 `luanti-server`，開啟「儲存」分頁，確認磁碟區已連接且「已加密」為「是」。
2. 點選同一個磁碟區 ID，確認類型為 gp3、容量為 20 GiB。
3. 透過 Session Manager 查詢容器掛載，核對主機與容器內的資料目錄。

```bash
sudo docker inspect -f '{{range .Mounts}}{{println .Source "->" .Destination}}{{end}}' luanti-server
```

## 驗收結果

- ✅ 已完成。主機已連接 20 GiB 的 gp3 磁碟區，EBS 加密已啟用。
- ✅ 主機的 `/opt/luanti/data` 已掛載至容器的 `/var/lib/minetest`。遊戲、模組與設定目錄也分別掛載。

[查看 EBS 加密與容器掛載截圖](https://github.com/dong920324/luanti-repo/blob/67d2b635fd4db13a6ec3ae1bcdfdcce8643f814a/r2-host/evidence/T04-01-ebs-encryption.png)

<!-- 24in -->
