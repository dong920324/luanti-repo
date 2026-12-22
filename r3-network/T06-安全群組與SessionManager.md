# R3｜T06 安全群組與 Session Manager

> 負責：R3 網路工程師．區域：雪梨 `ap-southeast-2`．VPC：預設 VPC `vpc-068fe21c568dac22d`

## 任務要求

只開遊戲埠、不開 SSH，管理主機改用 Session Manager。

## 安全群組設定

| 欄位 | 設定 |
|---|---|
| 名稱 | `luanti-game-sg` |
| ID | `sg-0842e796fe56feb87` |
| 描述 | `Luanti game port UDP 30000 only` |
| 掛在 | 主機 `luanti-server`（`i-0e20a6ad26072e203`） |
| 標籤 | `Project = luanti-game`、`Owner = R3` |

### 傳入規則

| 類型 | 通訊協定 | 連接埠 | 來源 | 用途 |
|---|---|---|---|---|
| 自訂 UDP | UDP | 30000 | 0.0.0.0/0 | 玩家連線 |

### 傳出規則

| 類型 | 通訊協定 | 連接埠 | 目的地 | 用途 |
|---|---|---|---|---|
| 自訂 UDP | UDP | 30000 | 0.0.0.0/0 | 遊戲 |
| HTTPS | TCP | 443 | 0.0.0.0/0 | Session Manager、下載更新與映像檔 |

- **不開 SSH（22）**。
- 安全群組會記住連線狀態，玩家連進來後的回應不需要另外放行。
- 傳出規則**一定要保留 HTTPS 443**，拿掉的話 Session Manager 會斷線。

## Session Manager 驗收

1. EC2 → 選 `luanti-server` → **連線** → **SSM Session Manager** → **連線**
2. 執行：

```bash
sudo docker ps
```

3. 看得到 `luanti-server` 容器、狀態是 `Up`，即為通過
4. 用客戶端連 `13.55.49.25:30000`（彈性 IP），連得上即為遊戲埠正常

### 連不上時檢查

| 檢查項目 | 負責 |
|---|---|
| 主機掛的 IAM 角色 `luanti-ec2-role` 有 `AmazonSSMManagedInstanceCore` | R4 |
| 安全群組傳出規則有 HTTPS 443 | R3 |
| 主機的 Ping 狀態是「在線」（連線頁面下方的 SSM 代理程式資訊） | R3 |

## 驗收結果

- ✅ 傳入只有 UDP 30000，沒有 SSH
- ✅ Session Manager 登入成功，容器正常執行
- ✅ 已貼標籤 `Project = luanti-game`、`Owner = R3`
- ✅ R2 重建容器（12/22）後再次確認，規則未受影響

## 注意

- R2 的 Metrics 端點 `127.0.0.1:30000/metrics` 只在主機內部，**不需要也不要**在安全群組開 TCP 30000
- 修改安全群組或開放新連接埠前，請先通知 R3
