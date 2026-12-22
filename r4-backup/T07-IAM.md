# T07 — IAM 權限與臨時憑證

## Solution
EC2 使用 instance profile 關聯 luanti-ec2-role，而非為備份程式保存 IAM User 長期 Access Key。備份 policy 限定 s3:PutObject 與 s3:AbortMultipartUpload 至備份 bucket 的 backups/*；SSM、CloudWatch 權限保留。媒體暫時上傳 policy 完成後移除。

## 驗證
- 實際備份上傳成功。測試寫入前綴以外及 GetObject 被拒絕；不將其他未確認的 action 標記為已測。
- systemd 備份服務使用 root。
- ssm-user 與 root 的預設 ~/.aws/credentials、~/.aws/config 不存在；三個憑證環境變數未設定；STS 呼叫身分為 assumed-role/luanti-ec2-role。
- 追加確認 root AWS CLI 所選憑證 provider 為 iam-role，access_key、secret_key 均不輸出金鑰或末碼。

~~~bash
sudo systemctl show luanti-r4-backup.service -p User -p Group -p EnvironmentFiles
sudo -H aws configure list | awk '
/access_key/ { print "access_key: " ($0 ~ /iam-role/ ? "iam-role" : "provider not confirmed") }
/secret_key/ { print "secret_key: " ($0 ~ /iam-role/ ? "iam-role" : "provider not confirmed") }'
~~~

預期／實測：兩欄均為 iam-role。此證據證實該執行身分當時使用角色憑證，非全主機完整憑證掃描。

![最小權限 S3 備份政策](evidence/T07-02-backup-policy-json-redacted.png)

![角色已附掛備份政策](evidence/T07-10-role-backup-policy-attached-redacted.png)

![允許寫入與拒絕越權測試](evidence/T07-14-iam-s3-write-and-denials-redacted.png)

![服務身分](evidence/T07-16-backup-service-user.png)

![ssm-user 與 root 預設憑證檢查](evidence/T07-17-credential-source-verification-redacted.png)

上圖原本的 CLI 欄位擷取包含遮蔽憑證尾碼，而非 provider，因此公開圖將該欄位完全遮住；實際 provider 以下列更正後的命令結果為準。

![IAM Role 憑證來源](evidence/T07-19-iam-role-provider-confirmed.png)

參考：[IAM Role 的 AWS CLI 使用方式](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-role.html)
