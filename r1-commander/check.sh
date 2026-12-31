#!/usr/bin/env bash
# R1 測試前總檢查：只查詢，不會修改任何 AWS 設定。
# 用法：在 AWS CloudShell 執行  bash check.sh
export AWS_DEFAULT_REGION="${LUANTI_REGION:-ap-southeast-2}" AWS_PAGER=""
SERVER="${LUANTI_SERVER:-luanti-server}"
BUCKET="${LUANTI_BUCKET:-luanti-world-backup-r4-20261222}"
PORT=30000
BAD=0

ok()   { echo "[正常] $1"; }
warn() { echo "[注意] $1"; BAD=$((BAD+1)); }
# 執行查詢；失敗時回報「查不到」，不當成正常
ask()  { local name="$1"; shift
         if ! OUT=$("$@" --output text 2>/dev/null); then warn "$name：查不到（權限不足或指令失敗）"; return 1; fi
         [ "$OUT" = "None" ] && OUT=""; return 0; }

echo "Luanti 測試前檢查  $(TZ=CST-8 date '+%Y-%m-%d %H:%M')（台灣時間）"
echo "----------------------------------------"

# 1. 主機
ID=""
if ask "主機" aws ec2 describe-instances --filters "Name=tag:Name,Values=$SERVER" "Name=instance-state-name,Values=pending,running,stopping,stopped" \
     --query 'Reservations[].Instances[].[InstanceId,State.Name,PublicIpAddress]'; then
  if [ -z "$OUT" ]; then warn "主機：找不到 $SERVER"
  elif [ "$(echo "$OUT" | wc -l)" -gt 1 ]; then warn "主機：有多台同名的 $SERVER，請人工確認"
  else
    read -r ID STATE IP <<<"$OUT"
    if [ "$STATE" = running ]; then ok "主機：執行中，IP $IP"; else warn "主機：目前是 $STATE，玩家連不進去"; fi
  fi
fi

# 2. 停止保護
if [ -n "$ID" ] && ask "停止保護" aws ec2 describe-instance-attribute --instance-id "$ID" --attribute disableApiStop --query 'DisableApiStop.Value'; then
  if [ "$OUT" = True ]; then ok "停止保護：已開啟"; else warn "停止保護：沒有開（找 R2）"; fi
fi
if [ -n "$ID" ] && ask "終止保護" aws ec2 describe-instance-attribute --instance-id "$ID" --attribute disableApiTermination --query 'DisableApiTermination.Value'; then
  if [ "$OUT" = True ]; then ok "終止保護：已開啟"; else warn "終止保護：沒有開（找 R2）"; fi
fi

# 3. 防火牆（查主機現在實際掛的安全群組，換群組也不用改這裡）
SG=""
if [ -n "$ID" ] && ask "防火牆" aws ec2 describe-instances --instance-ids "$ID" \
     --query 'Reservations[].Instances[].SecurityGroups[].GroupId | join(`,`, @)'; then
  SG="$OUT"
  [ -n "$SG" ] || warn "防火牆：主機沒有掛安全群組（找 R3）"
fi
if [ -n "$SG" ] && ask "防火牆" aws ec2 describe-security-groups --filters "Name=group-id,Values=$SG" \
     --query "SecurityGroups[].IpPermissions[?IpProtocol=='udp' && FromPort<=\`$PORT\` && ToPort>=\`$PORT\`][].IpRanges[].CidrIp"; then
  if [ -n "$OUT" ]; then ok "防火牆：UDP $PORT 開放給 $(echo $OUT)"; else warn "防火牆：沒有 UDP $PORT 的規則（找 R3）"; fi
fi

# 4. 備份
if ask "最新備份" aws s3api list-objects-v2 --bucket "$BUCKET" --prefix backups/ --query 'sort_by(Contents || `[]`, &LastModified)[-1].LastModified'; then
  # 備份超過 1000 份時會分頁，每頁各回傳一個時間，只取最新的
  OUT=$(echo "$OUT" | grep -v '^None$' | sort | tail -n 1)
  if [ -z "$OUT" ]; then warn "最新備份：沒有找到任何備份（找 R4）"
  elif ! LAST=$(date -d "$OUT" +%s 2>/dev/null); then warn "最新備份：看不懂時間 $OUT，請人工確認"
  else
    AGE=$(( ( $(date +%s) - LAST ) / 60 ))
    WHEN=$(TZ=CST-8 date -d "@$LAST" '+%m/%d %H:%M')
    if [ "$AGE" -le 30 ]; then ok "最新備份：$WHEN（$AGE 分鐘前）"; else warn "最新備份：$WHEN，已經 $AGE 分鐘沒有新備份（找 R4）"; fi
  fi
fi
if ask "備份版本控制" aws s3api get-bucket-versioning --bucket "$BUCKET" --query Status; then
  if [ "$OUT" = Enabled ]; then ok "備份版本控制：已開啟"; else warn "備份版本控制：沒有開（找 R4）"; fi
fi

# 5. 告警
if ask "告警" aws cloudwatch describe-alarms --query 'MetricAlarms[].[StateValue,AlarmName]'; then
  if [ -z "$OUT" ]; then warn "告警：一個都沒有（找 R5）"
  else
    TOTAL=$(echo "$OUT" | wc -l); NG=$(echo "$OUT" | grep -v '^OK' || true)
    if [ -z "$NG" ]; then ok "告警：$TOTAL 個，全部正常"
    else warn "告警：$TOTAL 個，下面這些不是正常狀態"; echo "$NG" | sed 's/^/         /'; fi
  fi
fi

# 6. AWS Config
if ask "AWS Config" aws configservice describe-configuration-recorder-status --query 'ConfigurationRecordersStatus[].recording'; then
  case "$OUT" in *True*) ok "AWS Config：記錄中";; *) warn "AWS Config：還沒開始記錄";; esac
fi

# 7. CloudFormation 堆疊（避免留下忘記刪的攻擊機）
if ask "CloudFormation" aws cloudformation describe-stacks --query 'Stacks[].[StackName,StackStatus]'; then
  if [ -z "$OUT" ]; then echo "[資訊] CloudFormation：目前沒有堆疊"
  else echo "[資訊] CloudFormation 堆疊，請確認都是需要的："; echo "$OUT" | sed 's/^/         /'; fi
fi

# 8. 預算（帳號 ID 只在執行時使用，不會印出來）
if ask "預算" aws sts get-caller-identity --query Account; then
  ACCT="$OUT"
  if ask "預算" aws budgets describe-budgets --account-id "$ACCT" --region us-east-1 \
       --query 'Budgets[].[CalculatedSpend.ActualSpend.Amount,BudgetLimit.Amount,BudgetName]'; then
    if [ -z "$OUT" ]; then warn "預算：沒有設定預算"
    else while read -r USED LIMIT NAME; do
        PCT=$(awk -v u="$USED" -v l="$LIMIT" 'BEGIN{printf "%d", (l>0)? u/l*100 : 0}')
        MSG="預算：$NAME 用了 US\$$USED / US\$$LIMIT（$PCT%）"
        if [ "$PCT" -lt 85 ]; then ok "$MSG"; else warn "$MSG"; fi
      done <<<"$OUT"
    fi
  fi
fi

echo "----------------------------------------"
if [ "$BAD" -eq 0 ]; then echo "結果：全部正常"; else echo "結果：有 $BAD 項要注意"; exit 1; fi
