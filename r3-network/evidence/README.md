# 驗收截圖

截圖請先遮蔽 12 碼 AWS 帳號 ID、Email 與姓名再上傳。命名規則：`T{任務編號}-{序號}-{內容}.png`

| 檔名 | 內容 |
|---|---|
| `T06-01-sg-inbound.png` | `luanti-game-sg` 傳入規則（只有 UDP 30000） |
| `T06-02-sg-outbound.png` | `luanti-game-sg` 傳出規則（UDP 30000、HTTPS 443） |
| `T06-03-ssm-docker-ps.png` | Session Manager 登入後執行 `sudo docker ps` |
| `T20-01-flowlogs-active.png` | 流程日誌 `luanti-flowlogs` 狀態作用中 |
| `T20-02-e6-query-result.png` | `E6-find-attack-IP` 查詢結果（來源 IP 已遮蔽） |
| `T21-02-nacl-after.png` | 演練後只剩規則 100 與 * |

> T21 演練規則 50 已於 12/21 刪除，所以只附演練後的畫面；演練過程見 `../T21-NACL封鎖演練.md`。
> 所有截圖已遮蔽 AWS 帳號 ID、ARN、使用者名稱、工作階段 ID。
