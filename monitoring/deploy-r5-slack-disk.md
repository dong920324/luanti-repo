# R5 部署與驗收手冊：SNS（通知服務）→ Slack（群組通知）

對應 Issue #23 / PR #27。既有正式環境已部署，以下指令僅供重建、變更審查與回滾；未經 R1 同意不得執行變更、發送真實通知或停止主機。

## 步驟 1：確認既有 CloudWatch（監控服務）五個告警與 SNS Topic（通知主題）

```bash
export AWS_DEFAULT_REGION=ap-southeast-2
aws cloudwatch describe-alarms \
  --query 'MetricAlarms[].[AlarmName,StateValue,Period,EvaluationPeriods,DatapointsToAlarm,AlarmActions[0]]' \
  --output table
SNS_ARN=$(aws sns list-topics --query "Topics[?ends_with(TopicArn, ':luanti-alarms')].TopicArn | [0]" --output text)
```

五個告警：心跳、記憶體、根磁碟、防火牆變更、備份刪除。既有 `luanti-r5-monitor` 負責前兩項；`r5-slack-notifier` 負責其餘三項。

## 步驟 2：確認共用 SSM Parameter Store（參數儲存庫）

現有兩條通知管線共用 `/luanti/r5/slack`（SecureString 加密字串）。只確認中繼資料，不顯示 Webhook（通知網址），不可覆寫或刪除共用參數。

```bash
aws ssm describe-parameters \
  --parameter-filters "Key=Name,Option=Equals,Values=/luanti/r5/slack" \
  --query 'Parameters[].[Name,Type]' --output table
```

若參數不存在或類型不符，先與 R1 確認；不要自行建立替代參數或公開 Webhook。

## 步驟 3：部署 SNS → Lambda（無伺服器函式）→ Slack

先將版本審查通過的 `slack-notifier.yaml` 放到 CloudShell（雲端命令列）。經批准後，先建立 Change Set（變更集）而不執行：

```bash
aws cloudformation deploy \
  --stack-name r5-slack-notifier \
  --template-file slack-notifier.yaml \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides \
    SnsTopicArn="$SNS_ARN" \
    SlackWebhookParamName="/luanti/r5/slack" \
    SkipAlarms="luanti-server-heartbeat,luanti-memory-high" \
    BackupBucketName="" \
  --no-execute-changeset
```

`SkipAlarms` 排除已由既有管線通知的心跳與記憶體告警，避免重複通知。`BackupBucketName` 在 R4/R1 確認前維持空白（停用直接 S3 事件轉發）。在 CloudFormation（基礎設施範本服務）確認變更集無非預期資源替換，經批准才執行。不要重複建立通知管線。

### 真實通知驗收（須另取得同意）

下列指令會對共用主題的訂閱者發送測試訊息，不是離線演練；全組確認後才執行一次：

```bash
aws sns publish --topic-arn "$SNS_ARN" \
  --subject "[R5 TEST] SNS to Slack" \
  --message "[R5 TEST] Approved notification test; no real incident."
```

確認 Slack `#luanti-測試`，遮蔽敏感資料後才記錄證據，不預填實測時間。

## 步驟 4：根磁碟告警 `luanti-disk-high`

CloudWatch Agent（監控代理程式）CWAgent / disk_used_percent，path=/、fstype=xfs、>=80%、60 秒 × 1/1、missing=notBreaching。

```bash
INSTANCE_ID=$(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=luanti-server" "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
aws cloudformation deploy \
  --stack-name r5-disk-alarm \
  --template-file disk-alarm.yaml \
  --parameter-overrides InstanceId="$INSTANCE_ID" SnsTopicArn="$SNS_ARN" DiskThreshold=80 \
  --no-execute-changeset
```

經批准才執行變更；確認指標有資料且告警結果正確，不以 OK 狀態單獨判定指標一定有資料。

## 步驟 5：確認心跳與記憶體告警 60 秒 × 1/1

```bash
aws cloudwatch describe-alarms \
  --alarm-names luanti-server-heartbeat luanti-memory-high \
  --query 'MetricAlarms[].[AlarmName,Period,EvaluationPeriods,DatapointsToAlarm,StateValue]' \
  --output table
```

既有告警已調整，無需重複修改。若發現差異，先與 R1 確認並保存原設定。

## 步驟 6：S3（物件儲存）備份刪除直接通知 — 待 R4、R1 確認

- 依 12/29 17:50 R4 回覆，確認雪梨區，備份桶與 SNS 同帳戶；只接受刪除標記建立事件（ObjectRemoved:DeleteMarkerCreated）與 backups/ 路徑，其他刪除或生命週期事件不轉發。實際桶名和帳戶仍須各自確認；R4 回報 R6 同意保留兩種通知比較延遲，不得停用既有稽核告警。
- R4 提供實際備份儲存桶名稱、擁有者帳號、區域、版本控制及刪除事件種類；R6 確認既有備份刪除告警是否與直接事件重疊。
- R5 新增解析器只接受設定的儲存桶及同區域刪除事件；摘要不列出物件名稱、IP、帳號或身份。S3 TestEvent（通知設定測試）與刪除事件分開呈現；未設定 BackupBucketName 不轉發 S3 事件。
- R1 同意後才備份現有 SNS Topic Policy（主題政策），只在原有政策附加以下最小權限聲明；不可覆蓋其他聲明。三個占位符須確認後替換，以下僅草案，不能直接部署。

```json
{
  "Sid": "AllowConfirmedR4BackupBucket",
  "Effect": "Allow",
  "Principal": {"Service": "s3.amazonaws.com"},
  "Action": "sns:Publish",
  "Resource": "<CONFIRMED_SNS_TOPIC_ARN>",
  "Condition": {
    "ArnEquals": {"aws:SourceArn": "<CONFIRMED_BUCKET_ARN>"},
    "StringEquals": {"aws:SourceAccount": "<CONFIRMED_BUCKET_OWNER_ACCOUNT>"}
  }
}
```

- 確認 SNS 主題與 S3 儲存桶同區域；若 SNS 啟用 KMS（金鑰管理服務）加密，另確認金鑰政策是否允許 S3 發布，不任意關閉加密。
- 經批准後才協調 R4 設定 Event Notification（事件通知），保留既有通知；事件只選 s3:ObjectRemoved:DeleteMarkerCreated，前綴只選 backups/。先審閱步驟 3 的變更集，將 BackupBucketName 改成已確認名稱後才部署。
- 從儲存庫根目錄執行離線測試：`python -m unittest discover -s monitoring -p 'test_slack_notifier_s3.py' -v`。真實通知驗收須另外取得同意，不刪除正式備份。

## 清理與回滾

僅在 R1 確認演練結束並批准後，才可移除本次建立的兩個 Stack（堆疊）。先協調 R4 移除新增的 S3 事件通知及原政策中本次新增的權限聲明；不得改動 R6 或既有通知管線。

```bash
aws cloudformation delete-stack --stack-name r5-disk-alarm
aws cloudformation delete-stack --stack-name r5-slack-notifier
```

保留既有 `luanti-r5-monitor`、共用 `luanti-alarms`、Email（電子郵件）訂閱及 `/luanti/r5/slack`。不要停止主機或刪除共用參數。
