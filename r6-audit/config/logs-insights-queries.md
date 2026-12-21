# R6｜Logs Insights 查詢

> 時間欄位預設是 UTC，要加 8 小時才是台灣時間。可在 Logs Insights 右上角的時區設定改成「本機」。

## Q1 玩家進出紀錄（日誌群組 `luanti-server-log`）

```
fields @timestamp, @message
| filter @message like /joins game|leaves game/
| sort @timestamp desc
| limit 50
```

## Q2 安全群組變更（日誌群組 `luanti-cloudtrail-log`）

```
fields @timestamp, eventName, userIdentity.arn, sourceIPAddress, requestParameters.groupId
| filter eventSource = "ec2.amazonaws.com" and eventName like /SecurityGroup/ and eventName not like /^Describe/
| sort @timestamp desc
| limit 20
```

## Q3 備份桶刪除紀錄（日誌群組 `luanti-cloudtrail-log`）

```
fields @timestamp, eventName, userIdentity.arn, sourceIPAddress, requestParameters.bucketName, requestParameters.key
| filter eventSource = "s3.amazonaws.com" and eventName like /DeleteObject/
| sort @timestamp desc
| limit 20
```

## 怎麼看「是誰」

攻擊手是切換角色進來的，`userIdentity.arn` 會長這樣：

```
arn:aws:sts::<我們的帳號ID>:assumed-role/<事故角色名稱>/<對方的使用者名稱>
```

最後一段就是動手的人，再搭配 `sourceIPAddress` 回報給 R1。截圖上傳 GitHub 前要遮掉帳號 ID。
