# R6｜Logs Insights 查詢

> ⚠️ **看時間要看 `eventTime`，不要看 `@timestamp`**
>
> | 欄位 | 是什麼 | 用途 |
> |---|---|---|
> | `eventTime` | 事件**實際發生**的時間（UTC，要加 8 小時） | 填事故報告、計分表的攻方動手時間 |
> | `@timestamp` | 紀錄**送進 Logs** 的時間，通常晚 1～5 分鐘 | 對照告警為什麼在那個時間響 |
>
> 右上角時區改成「本機」只會換算 `@timestamp`，`eventTime` 永遠是 UTC，例如 `2026-12-24T06:22:03Z` = 台灣時間 14:22:03。
>
> Q1 是伺服器 log，沒有 `eventTime`，看 `@timestamp` 即可。

## Q1 玩家進出紀錄（日誌群組 `luanti-server-log`）

```
fields @timestamp, @message
| filter @message like /joins game|leaves game/
| sort @timestamp desc
| limit 50
```

## Q2 安全群組變更（日誌群組 `luanti-cloudtrail-log`）

```
fields eventTime, @timestamp, eventName, userIdentity.arn, sourceIPAddress, requestParameters.groupId
| filter eventSource = "ec2.amazonaws.com" and eventName like /SecurityGroup/ and eventName not like /^Describe/
| sort eventTime desc
| limit 20
```

## Q3 備份桶刪除紀錄（日誌群組 `luanti-cloudtrail-log`）

```
fields eventTime, @timestamp, eventName, userIdentity.arn, sourceIPAddress, requestParameters.key, requestParameters.versionId
| filter eventSource = "s3.amazonaws.com" and eventName like /DeleteObject/
| sort eventTime desc
| limit 20
```

`requestParameters.versionId` 有值：刪的是特定版本，通常是**移除刪除標記（救回）**；空白：一般刪除，通常是**攻擊**。

## Q4 E3 + E4 一起看（匯出時間線用）

```
fields eventTime, @timestamp, eventName, userIdentity.arn, sourceIPAddress, requestParameters.groupId, requestParameters.key
| filter (eventSource = "ec2.amazonaws.com" and eventName like /SecurityGroup/ and eventName not like /^Describe/)
      or (eventSource = "s3.amazonaws.com" and eventName like /DeleteObject/)
| sort eventTime asc
```

## 怎麼看「是誰」

攻擊手是切換角色進來的，`userIdentity.arn` 會長這樣：

```
arn:aws:sts::<我們的帳號ID>:assumed-role/<事故角色名稱>/<攻擊機 ID>
```

- 角色名稱是事故角色（例如 `team1-AttackRole`）：外部攻擊
- 角色名稱是 `AccountFullAccessRole`：組員自己
- 角色名稱是 `CloudFormationRoleManager...`：CloudFormation 自動建立或刪除資源，不是攻擊

> ⚠️ 查詢**不要**預先排除 CloudFormation。告警的篩選條件會抓所有人的安全群組變更，查詢若排除 CloudFormation，就會出現「有告警信、卻查不到是誰」的情況（2026-12-24 15:48、15:50 的告警就是這樣）。先看完全部紀錄再判斷；整理報告、只想看攻擊時，再加上：
>
> ```
> | filter userIdentity.arn not like /CloudFormation/
> ```

搭配 `sourceIPAddress` 回報給 R1。截圖上傳 GitHub 前要遮掉帳號 ID 和組員 IP。

> CloudTrail 事件歷史記錄的「事件時間」就是 `eventTime`，而且已換算成台灣時間；E1、E3 這類管理事件直接在那裡看最快，E4 的 S3 刪檔只能用 Q3。
