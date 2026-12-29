#!/usr/bin/env bash
# ============================================================
# R3 網路工程師：指令化工具（在 AWS CloudShell 執行）
# 用法：bash r3-commands.sh <動作> [參數]
#   bash r3-commands.sh help
# ============================================================
set -euo pipefail

export AWS_DEFAULT_REGION=ap-southeast-2
export AWS_PAGER=""

# ---- 設定（不寫帳號 ID，執行時自動抓）----
NACL_ID="${NACL_ID:-acl-07c6897698efd2fdc}"     # 預設 VPC 的 NACL
GAME_PORT="${GAME_PORT:-30000}"
STACK="${STACK:-r3-network}"
TEMPLATE="${TEMPLATE:-../config/r3-network.yaml}"
# 自己人的 IP 開頭不寫在 repo 裡（repo 是公開的）：執行 block_ip 時才問，
# 或事先在 CloudShell 執行 export SAFE_PREFIX=你們的IP開頭
SAFE_PREFIX="${SAFE_PREFIX:-}"

now() { TZ=Asia/Taipei date '+%F %T'; }

# 從 r3-network 堆疊的 Outputs 讀值，安全群組重建後也不會查錯
stack_output() {
  aws cloudformation describe-stacks --stack-name "$STACK" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text 2>/dev/null || true
}
SG_ID="${SG_ID:-$(stack_output GameSecurityGroupId)}"
FLOW_LOG_GROUP="${FLOW_LOG_GROUP:-$(stack_output FlowLogGroupName)}"
need_sg() { [ -n "$SG_ID" ] && [ "$SG_ID" != "None" ] || { echo "找不到堆疊 $STACK 的 GameSecurityGroupId，請先部署，或用 SG_ID=sg-xxx 指定"; exit 1; }; }

# ---------- E3：檢查遊戲埠規則還在不在 ----------
check() {
  need_sg
  echo "[$(now)] 檢查 $SG_ID 的傳入規則"
  local n
  n=$(aws ec2 describe-security-group-rules \
        --filters Name=group-id,Values="$SG_ID" \
        --query "length(SecurityGroupRules[?!IsEgress && IpProtocol=='udp' && FromPort==\`$GAME_PORT\` && CidrIpv4=='0.0.0.0/0'])" \
        --output text)
  if [ "$n" -ge 1 ]; then
    echo "OK：UDP $GAME_PORT 0.0.0.0/0 還在"
  else
    echo "壞了：UDP $GAME_PORT 不見了，執行 bash r3-commands.sh restore"
    return 1
  fi
}

# ---------- E3：把遊戲埠規則加回去 ----------
restore() {
  need_sg
  echo "[$(now)] 把 UDP $GAME_PORT 加回 $SG_ID"
  aws ec2 authorize-security-group-ingress --group-id "$SG_ID" \
    --ip-permissions "IpProtocol=udp,FromPort=$GAME_PORT,ToPort=$GAME_PORT,IpRanges=[{CidrIp=0.0.0.0/0,Description='Luanti players'}]" \
    --query 'Return' --output text \
  || echo "（規則可能本來就在，沒關係）"
  check
}

# ---------- E3：一直盯著，規則不見就自動加回（Ctrl+C 停止）----------
watch_sg() {
  echo "[$(now)] 每 20 秒檢查一次，按 Ctrl+C 停止"
  while true; do
    check || restore
    sleep 20
  done
}

# ---------- E6：查鬧場的來源 IP（最近 N 分鐘，預設 15）----------
find_ip() {
  local minutes="${1:-15}"
  echo "[$(now)] 查最近 $minutes 分鐘連 UDP $GAME_PORT 的來源 IP"
  local qid
  qid=$(aws logs start-query --log-group-name "$FLOW_LOG_GROUP" \
        --start-time $(( $(date +%s) - minutes*60 )) --end-time "$(date +%s)" \
        --query-string "fields srcAddr, dstPort | filter dstPort = $GAME_PORT | stats count(*) as hits by srcAddr | sort hits desc | limit 20" \
        --query queryId --output text)
  sleep 8
  echo "來源 IP            hits"
  aws logs get-query-results --query-id "$qid" --output json \
    | jq -r '.results[] | map({(.field): .value}) | add | "\(.srcAddr)\t\(.hits)"'
  echo "提醒：自己人的 IP 不要封鎖，封鎖前先比對組員的 IP"
}

# ---------- E6：用 NACL 封鎖 IP（規則編號要小於 100）----------
block_ip() {
  local rule="${1:?要給規則編號，例如 50}" cidr="${2:?要給 IP，例如 3.25.10.8/32}"
  if [ "$rule" -ge 100 ]; then echo "規則編號要小於 100"; return 1; fi
  if [ -z "$SAFE_PREFIX" ]; then
    read -r -p "自己人的 IP 開頭（例如 a.b.，不封鎖這段；直接 Enter 跳過檢查）：" SAFE_PREFIX
  fi
  if [ -n "$SAFE_PREFIX" ]; then
    case "$cidr" in "$SAFE_PREFIX"*) echo "這是自己人的 IP，不封鎖"; return 1;; esac
  fi
  echo "[$(now)] NACL 規則 $rule：拒絕 $cidr"
  aws ec2 create-network-acl-entry --network-acl-id "$NACL_ID" --ingress \
    --rule-number "$rule" --protocol -1 --cidr-block "$cidr" --rule-action deny
  nacl
}

# ---------- E6：擋錯了，解除封鎖 ----------
unblock() {
  local rule="${1:?要給規則編號，例如 50}"
  echo "[$(now)] 移除 NACL 規則 $rule"
  aws ec2 delete-network-acl-entry --network-acl-id "$NACL_ID" --ingress --rule-number "$rule"
  nacl
}

# ---------- 看 NACL 目前的傳入規則 ----------
nacl() {
  aws ec2 describe-network-acls --network-acl-ids "$NACL_ID" \
    --query 'NetworkAcls[0].Entries[?!Egress].[RuleNumber,RuleAction,CidrBlock]' --output table
}

# ---------- 看最近誰刪了遊戲埠規則（CloudTrail）----------
who() {
  aws cloudtrail lookup-events \
    --lookup-attributes AttributeKey=EventName,AttributeValue=RevokeSecurityGroupIngress \
    --max-results 10 --query 'Events[].[EventTime,Username]' --output table
}

# ---------- CloudFormation：部署前檢查（講義單元四）----------
lint() {
  cfn-lint "$TEMPLATE" && echo "cfn-lint 通過（沒有輸出 = 沒有錯）"
}

# ---------- CloudFormation：建立變更集，先預覽不執行（講義單元二、五）----------
plan() {
  local vpc="${1:?要給 VPC ID}" topic="${2:?要給 SNS 主題 ARN}"
  local loggroup="${3:-luanti-vpc-flowlogs-v2}"
  local type=UPDATE
  aws cloudformation describe-stacks --stack-name "$STACK" >/dev/null 2>&1 || type=CREATE
  local cs="r3-$(date +%Y%m%d-%H%M%S)"
  aws cloudformation create-change-set --stack-name "$STACK" --change-set-name "$cs" \
    --change-set-type "$type" --template-body "file://$TEMPLATE" \
    --capabilities CAPABILITY_IAM \
    --parameters ParameterKey=VpcId,ParameterValue="$vpc" ParameterKey=AlertTopicArn,ParameterValue="$topic" \
                 ParameterKey=FlowLogGroupName,ParameterValue="$loggroup"
  aws cloudformation wait change-set-create-complete --stack-name "$STACK" --change-set-name "$cs" || true
  aws cloudformation describe-change-set --stack-name "$STACK" --change-set-name "$cs" \
    --query 'Changes[].ResourceChange.[Action,LogicalResourceId,Replacement]' --output table
  echo "確認上面沒有 Replacement=True，再執行：bash r3-commands.sh apply $cs"
}

# ---------- CloudFormation：執行變更集（要你輸入 yes 才會跑）----------
apply() {
  local cs="${1:?要給變更集名稱}"
  read -r -p "確定要執行變更集 $cs 嗎？輸入 yes：" ans
  [ "$ans" = "yes" ] || { echo "取消"; return 1; }
  local cstype
  cstype=$(aws cloudformation describe-change-set --stack-name "$STACK" --change-set-name "$cs" \
             --query ChangeSetType --output text 2>/dev/null || echo UPDATE)
  aws cloudformation execute-change-set --stack-name "$STACK" --change-set-name "$cs"
  echo "等待完成（通常 1～3 分鐘）..."
  if [ "$cstype" = "CREATE" ]; then
    aws cloudformation wait stack-create-complete --stack-name "$STACK"
  else
    aws cloudformation wait stack-update-complete --stack-name "$STACK"
  fi
  aws cloudformation describe-stacks --stack-name "$STACK" --query 'Stacks[0].[StackStatus,Outputs]' --output table
}

# ---------- CloudFormation：漂移偵測，抓出被偷改的設定（講義單元二）----------
drift() {
  local id
  id=$(aws cloudformation detect-stack-drift --stack-name "$STACK" --query StackDriftDetectionId --output text)
  aws cloudformation wait stack-drift-detection-complete --stack-drift-detection-id "$id" 2>/dev/null || sleep 20
  aws cloudformation describe-stack-resource-drifts --stack-name "$STACK" \
    --query 'StackResourceDrifts[].[LogicalResourceId,StackResourceDriftStatus]' --output table
}

help() {
  cat <<'EOF'
R3 指令（在 CloudShell 的 scripts 資料夾執行）
  E3 防火牆
    check                    檢查 UDP 30000 還在不在
    restore                  把 UDP 30000 加回去
    watch_sg                 每 20 秒檢查，不見就自動加回（Ctrl+C 停止）
    who                      看最近誰刪了規則（CloudTrail）
  E6 鬧場
    find_ip [分鐘]           查最近幾分鐘的來源 IP（預設 15）
    block_ip <編號> <IP/32>  NACL 封鎖，例如 block_ip 50 3.25.10.8/32
    unblock <編號>           解除封鎖
    nacl                     看 NACL 規則
  CloudFormation
    lint                     cfn-lint 檢查範本
    plan <VPC ID> <SNS ARN> [日誌群組名稱]  建立變更集並預覽（不會執行）
    apply <變更集名稱>       執行變更集（要輸入 yes）
    drift                    漂移偵測
EOF
}

"${1:-help}" "${@:2}"
