# R5 部署手冊：SNS → Slack 轉發與硬碟告警（Issue #23）

本手冊對應 GitHub Issue #23，提供兩份獨立且不覆蓋既有資源的 CloudFormation 範本：
- `slack-notifier.yaml`：訂閱既有 SNS Topic（`luanti-alarms`），將所有綁定該 Topic 的告警（心跳、記憶體、防火牆、備份刪除、硬碟）轉發至 Slack；Webhook 存放在 AWS SSM Parameter Store（`SecureString`），不進公開 Repo。
- `disk-alarm.yaml`：新增根磁碟用量過高告警 `luanti-disk-high`（`CWAgent / disk_used_percent`，`path=/`、`fstype=xfs`，`>= 80%`、`60s × 1/1`、`missing=notBreaching`）。

所有操作皆建議在 **AWS CloudShell（雪梨區 `ap-southeast-2`）** 執行，並先用 `--no-execute-changeset` 檢查變更集。

---

## 步驟 1：先唯讀檢查現有 4 個告警與 SNS Topic

```bash
export AWS_DEFAULT_REGION=ap-southeast-2

# 1. 查看所有現有告警的週期、評估次數與 SNS 綁定
aws cloudwatch describe-alarms \
  --query 'MetricAlarms[].[AlarmName,StateValue,Period,EvaluationPeriods,DatapointsToAlarm,AlarmActions[0]]' \
  --output table

# 2. 取得 luanti-alarms SNS Topic ARN（存在目前 session 變數，不印到截圖）
SNS_ARN=$(aws sns list-topics --query "Topics[?ends_with(TopicArn, ':luanti-alarms')].TopicArn | [0]" --output text)
echo "SNS_ARN 已取得：${SNS_ARN:+OK}"
```

> 若查到「防火牆」或「備份刪除」告警的 `AlarmActions` 還沒指到 `luanti-alarms`，請先與 R6 / R1 確認後再補上同一 SNS Topic，即可自動一起收到 Slack 通知。

---

## 步驟 2：將 Slack Webhook 存入 SSM 加密參數（SecureString）

不要把 Webhook 貼到 GitHub、Slack 群組或截圖裡，用 `read -rsp` 隱藏輸入：

```bash
read -rsp "貼上 Slack Incoming Webhook URL（不會顯示在畫面）: " SLACK_WEBHOOK
echo ""

aws ssm put-parameter \
  --name "/luanti/r5/slack-webhook" \
  --type "SecureString" \
  --value "$SLACK_WEBHOOK" \
  --overwrite

unset SLACK_WEBHOOK
```

---

## 步驟 3：部署 SNS → Lambda → Slack（先看變更集再執行）

先把 `slack-notifier.yaml` 上傳到 CloudShell，執行：

```bash
# 先產生變更集檢查（不會立刻建立資源）
aws cloudformation deploy \
  --stack-name r5-slack-notifier \
  --template-file slack-notifier.yaml \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides \
    SnsTopicArn="$SNS_ARN" \
    SlackWebhookParamName="/luanti/r5/slack-webhook" \
  --no-execute-changeset
```

到 AWS Console → CloudFormation → `r5-slack-notifier` → Change sets 確認沒有異常後，拿掉 `--no-execute-changeset` 再跑一次正式部署。

### 測試 Slack 通知（不會停機、不會改告警）

```bash
aws sns publish \
  --topic-arn "$SNS_ARN" \
  --subject "[R5 測試] Luanti SNS → Slack 轉發驗證" \
  --message "這是 R5 告警轉發測試訊息，確認透過 SSM 加密參數送達 Slack。"
```

確認 `#luanti-測試` 收到訊息後，**截圖並遮蔽任何敏感資訊**，補貼到 GitHub Issue #23！

---

## 步驟 4：部署硬碟告警 `luanti-disk-high`

```bash
# 取得 Luanti 主機 InstanceId（不印出截圖）
INSTANCE_ID=$(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=luanti-server" "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
echo "INSTANCE_ID 已取得：${INSTANCE_ID:+OK}"

# 先產生變更集檢查
aws cloudformation deploy \
  --stack-name r5-disk-alarm \
  --template-file disk-alarm.yaml \
  --parameter-overrides \
    InstanceId="$INSTANCE_ID" \
    SnsTopicArn="$SNS_ARN" \
    DiskThreshold=80 \
  --no-execute-changeset
```

確認變更集只會新增 `luanti-disk-high` 後，拿掉 `--no-execute-changeset` 正式部署，並確認新告警狀態為 `OK`（主機開機後）。

---

## 步驟 5：確認心跳與記憶體告警為 `60s × 1/1`（修改前先備份）

```bash
# 先備份原設定到本機暫存檔
aws cloudwatch describe-alarms \
  --alarm-names luanti-server-heartbeat luanti-memory-high \
  --output json > /tmp/r5-alarms-backup.json
```

若 `luanti-memory-high` 仍為 `2/2`，在 CloudWatch Console 或 CLI 僅將 `EvaluationPeriods` 與 `DatapointsToAlarm` 改為 `1`（保留原本主機維度、80% 門檻、`missing=notBreaching` 與 `luanti-alarms` SNS）。

---

## 清理與退回方式

若課程結束或需要退回，直接刪除兩個 CloudFormation Stack 與 SSM 參數即可，不影響既有主機、Email 訂閱或其他組員告警：

```bash
aws cloudformation delete-stack --stack-name r5-disk-alarm
aws cloudformation delete-stack --stack-name r5-slack-notifier
aws ssm delete-parameter --name "/luanti/r5/slack-webhook"
```
