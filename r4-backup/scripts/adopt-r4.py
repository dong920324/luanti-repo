#!/usr/bin/env python3
"""Bring the existing R4 resources (T07-T11) under CloudFormation. Run in CloudShell.

  python3 adopt-r4.py check          compare the live settings with the template (read-only)
  python3 adopt-r4.py plan import    step 1: import everything unchanged; prints a summary for Slack
  python3 adopt-r4.py plan improve   step 2: add hourly snapshots, next to the daily ones
  python3 adopt-r4.py apply NAME     execute one reviewed change set
  python3 adopt-r4.py drift          compare the stack with the live settings

"plan" only creates a change set; it changes no resource. "apply" runs exactly
that change set, refuses any removal or replacement, and needs a typed "yes".
"""
import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

REGION = "ap-southeast-2"
STACK = "luanti-r4-storage"
ROLE = "luanti-ec2-role"
POLICY = "luanti-s3-backup-policy"
SNAPSHOTS = "luanti-r4-ebs-snapshot-policy"
VOLUME = "luanti-server-ebs"
BACKUP, MEDIA = "luanti-world-backup-", "luanti-media-"
BASE = Path(__file__).resolve().parent.parent
TEMPLATES = {"import": BASE / "cfn/03-r4-import.yaml", "improve": BASE / "cfn/04-r4-improve.yaml"}
RESOURCES = BASE / "config/r4-import-resources.json.template"
READY = ("IMPORT_COMPLETE", "UPDATE_COMPLETE", "UPDATE_ROLLBACK_COMPLETE", "IMPORT_ROLLBACK_COMPLETE")
TAIPEI = timezone(timedelta(hours=8))
NAMES = {"HostRole": "主機角色", "HostInstanceProfile": "主機執行個體設定檔", "BackupWritePolicy": "備份寫入政策",
         "BackupBucket": "S3 儲存庫（存檔備份）", "MediaBucket": "S3 媒體庫（材質）",
         "MediaBucketPolicy": "S3 媒體庫的桶政策", "SnapshotPolicy": "EBS 快照排程"}
ACTIONS = {"Import": "匯入", "Modify": "修改", "Add": "新增", "Remove": "刪除", "Dynamic": "未定"}
POLL = 5


def aws(*args):
    result = subprocess.run(["aws", *args, "--region", REGION, "--output", "json"],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(mask(result.stderr.strip()) or "aws 指令失敗")
    return json.loads(result.stdout) if result.stdout.strip() else {}


def mask(text):
    return re.sub(r"(?<!\d)\d{12}(?!\d)", "<ACCOUNT_ID>", text)


def optional(missing, *args):
    """Like aws(), but None if the setting does not exist."""
    try:
        return aws(*args)
    except RuntimeError as error:
        if missing in str(error):
            return None
        raise


def as_list(value):
    return value if isinstance(value, list) else [value]


def statements(document):
    """A policy document in one comparable form."""
    if isinstance(document, str):
        document = json.loads(document)
    return [{k: sorted(as_list(v)) if k in ("Action", "Resource") else v for k, v in s.items()}
            for s in as_list(document["Statement"])]


def tags(items):
    # aws:* tags are added by AWS itself, for example by CloudFormation.
    return {t["Key"]: t["Value"] for t in items or [] if not t["Key"].startswith("aws:")}


def one(items, what):
    if len(items) != 1:
        raise RuntimeError(f"{what}應該剛好 1 個，實際找到 {len(items)} 個，請先人工確認")
    return items[0]


def discover():
    buckets = [b["Name"] for b in aws("s3api", "list-buckets")["Buckets"]]
    policies = aws("iam", "list-policies", "--scope", "Local")["Policies"]
    snapshots = aws("dlm", "get-lifecycle-policies")["Policies"]
    return {"backup": one([b for b in buckets if b.startswith(BACKUP)], "S3 儲存庫"),
            "media": one([b for b in buckets if b.startswith(MEDIA)], "S3 媒體庫"),
            "policy": one([p for p in policies if p["PolicyName"] == POLICY], "備份寫入政策"),
            "dlm": one([p for p in snapshots if p.get("Description") == SNAPSHOTS], "快照排程")["PolicyId"]}


def compare(found, improved=False):
    """Return the differences between the live settings and the template.

    CloudFormation does not check this during an import.
    """
    wrong = []

    def same(what, actual, expected):
        if actual != expected:
            wrong.append(f"{what}\n    現況：{mask(json.dumps(actual, ensure_ascii=False, sort_keys=True))}"
                         f"\n    範本：{mask(json.dumps(expected, ensure_ascii=False, sort_keys=True))}")

    backup, media = found["backup"], found["media"]
    for bucket, label, public, name in ((backup, "S3 儲存庫", False, "luanti-game-backup"),
                                        (media, "S3 媒體庫", True, media)):
        block = aws("s3api", "get-public-access-block", "--bucket", bucket)["PublicAccessBlockConfiguration"]
        same(f"{label}的封鎖公開存取", block, {
            "BlockPublicAcls": True, "IgnorePublicAcls": True,
            "BlockPublicPolicy": not public, "RestrictPublicBuckets": not public})
        rules = aws("s3api", "get-bucket-encryption", "--bucket", bucket)["ServerSideEncryptionConfiguration"]["Rules"]
        same(f"{label}的加密", [r["ApplyServerSideEncryptionByDefault"] for r in rules], [{"SSEAlgorithm": "AES256"}])
        same(f"{label}的標籤", tags(aws("s3api", "get-bucket-tagging", "--bucket", bucket)["TagSet"]),
             {"Project": "luanti-game", "Name": name})
    same("S3 儲存庫的版本控制", aws("s3api", "get-bucket-versioning", "--bucket", backup).get("Status"), "Enabled")
    same("S3 媒體庫的版本控制", aws("s3api", "get-bucket-versioning", "--bucket", media).get("Status"), None)
    same("S3 儲存庫的生命週期",
         aws("s3api", "get-bucket-lifecycle-configuration", "--bucket", backup)["Rules"],
         [{"ID": "luanti-r4-backup-lifecycle", "Status": "Enabled",
           "Filter": {"And": {"Prefix": "backups/", "ObjectSizeGreaterThan": 1048576}},
           "Transitions": [{"Days": 30, "StorageClass": "STANDARD_IA"}]}])
    same("S3 媒體庫的生命週期", optional("NoSuchLifecycleConfiguration", "s3api",
                                   "get-bucket-lifecycle-configuration", "--bucket", media), None)
    same("S3 儲存庫的桶政策", optional("NoSuchBucketPolicy", "s3api", "get-bucket-policy", "--bucket", backup), None)
    same("S3 媒體庫的桶政策",
         statements(aws("s3api", "get-bucket-policy", "--bucket", media)["Policy"]),
         [{"Sid": "AllowPublicMediaReadOverHTTPS", "Effect": "Allow", "Principal": "*",
           "Action": ["s3:GetObject"], "Resource": [f"arn:aws:s3:::{media}/media/*"],
           "Condition": {"Bool": {"aws:SecureTransport": "true"}}}])
    for bucket, label in ((backup, "S3 儲存庫"), (media, "S3 媒體庫")):
        notify = aws("s3api", "get-bucket-notification-configuration", "--bucket", bucket)
        if not (improved and bucket == backup):
            same(f"{label}的事件通知", notify, {})

    same("主機角色的信任對象",
         statements(aws("iam", "get-role", "--role-name", ROLE)["Role"]["AssumeRolePolicyDocument"]),
         [{"Effect": "Allow", "Principal": {"Service": "ec2.amazonaws.com"}, "Action": ["sts:AssumeRole"]}])
    attached = aws("iam", "list-attached-role-policies", "--role-name", ROLE)["AttachedPolicies"]
    same("主機角色的政策", sorted(p["PolicyArn"] for p in attached),
         sorted([found["policy"]["Arn"], "arn:aws:iam::aws:policy/CloudWatchAgentServerPolicy",
                 "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"]))
    same("主機角色的內嵌政策", aws("iam", "list-role-policies", "--role-name", ROLE)["PolicyNames"], [])
    profiles = aws("iam", "list-instance-profiles-for-role", "--role-name", ROLE)["InstanceProfiles"]
    same("執行個體設定檔", [p["InstanceProfileName"] for p in profiles], [ROLE])
    version = aws("iam", "get-policy-version", "--policy-arn", found["policy"]["Arn"],
                  "--version-id", found["policy"]["DefaultVersionId"])["PolicyVersion"]
    same("備份寫入政策", statements(version["Document"]),
         [{"Sid": "UploadLuantiWorldBackup", "Effect": "Allow",
           "Action": ["s3:AbortMultipartUpload", "s3:PutObject"],
           "Resource": [f"arn:aws:s3:::{backup}/backups/*"]}])

    live = aws("dlm", "get-lifecycle-policy", "--policy-id", found["dlm"])["Policy"]
    found["snapshot_role"] = live["ExecutionRoleArn"]
    details = live["PolicyDetails"]
    same("快照排程的狀態", live["State"], "ENABLED")
    same("快照排程的類型", [details.get("PolicyType"), details.get("ResourceTypes")],
         ["EBS_SNAPSHOT_MANAGEMENT", ["VOLUME"]])
    same("快照排程的目標", tags(details["TargetTags"]), {"Name": VOLUME})

    def clean(schedule):
        # Drop empty values and zeros that only mean "not used".
        rule = {k: v for k, v in schedule["RetainRule"].items() if v}
        return {k: v for k, v in {**schedule, "RetainRule": rule}.items() if v not in (None, [], {}, False)}
    schedules = [clean(s) for s in details["Schedules"]]
    if improved:
        schedules = [s for s in schedules if s["Name"] != "luanti-hourly-snapshot"]
    same("快照排程的內容", schedules,
         [{"Name": "luanti-daily-snapshot", "CopyTags": True,
           "CreateRule": {"Location": "CLOUD", "Interval": 24, "IntervalUnit": "HOURS", "Times": ["09:00"]},
           "RetainRule": {"Count": 7}}])
    same("快照排程的其他設定", {k: v for k, v in (details.get("Parameters") or {}).items() if v}, {})
    return wrong


def get_stack():
    found = optional("does not exist", "cloudformation", "describe-stacks", "--stack-name", STACK)
    return found["Stacks"][0] if found else None


def require_same(improved=False):
    found = discover()
    wrong = compare(found, improved)
    if wrong:
        print("現況和範本不同：\n" + "\n".join(f"  - {w}" for w in wrong))
        raise RuntimeError("有差異，已停止。請由 R4 修正範本，不要改 AWS 設定來配合")
    print("[OK] 現況和範本一致")
    return found


def check(_args):
    stack = get_stack()
    require_same(improved=bool(stack and stack.get("Outputs")))


def parameter(key, value=None):
    return {"ParameterKey": key, **({"UsePreviousValue": True} if value is None else {"ParameterValue": value})}


def wait_change_set(name):
    while True:
        # Follow pages: a cut list could hide a removal.
        plan = aws("cloudformation", "describe-change-set", "--stack-name", STACK, "--change-set-name", name)
        if plan["Status"] not in ("CREATE_PENDING", "CREATE_IN_PROGRESS"):
            return plan
        time.sleep(POLL)


def problems(plan, kind):
    """Reasons not to execute this change set."""
    bad = []
    changes = [c["ResourceChange"] for c in plan.get("Changes") or []]
    allowed = "Import" if kind == "import" else "Modify"
    for c in changes:
        name = NAMES.get(c["LogicalResourceId"], c["LogicalResourceId"])
        if c["Action"] != allowed:
            bad.append(f"{name}：動作是「{ACTIONS.get(c['Action'], c['Action'])}」")
        if c.get("Replacement") in ("True", "Conditional"):
            bad.append(f"{name}：可能會被取代")
    if kind == "import" and {c["LogicalResourceId"] for c in changes} != set(NAMES):
        bad.append(f"應該匯入 {len(NAMES)} 項，實際 {len(changes)} 項")
    if plan.get("NextToken"):
        bad.append("變更太多，無法一次看完")
    return bad


def summary(plan, kind, name):
    bad = problems(plan, kind)
    lines = [f"【R4】變更集摘要：{'匯入現有備份資源' if kind == 'import' else '增加每小時快照'}",
             f"產生時間：{datetime.now(TAIPEI):%m/%d %H:%M}　變更集：{name}", ""]
    for c in (c["ResourceChange"] for c in plan.get("Changes") or []):
        fields = sorted({d["Target"].get("Name") or d["Target"].get("Attribute", "")
                         for d in c.get("Details") or [] if d.get("Target")} - {""})
        replace = {"True": "是", "Conditional": "可能"}.get(c.get("Replacement"), "否")
        lines.append(f"• {ACTIONS.get(c['Action'], c['Action'])}：{NAMES.get(c['LogicalResourceId'], c['LogicalResourceId'])}"
                     f"（取代：{replace}{'，欄位：' + '、'.join(fields) if fields else ''}）")
    count = {a: sum(c["ResourceChange"]["Action"] == a for c in plan.get("Changes") or []) for a in ACTIONS}
    replaced = sum(c["ResourceChange"].get("Replacement") in ("True", "Conditional") for c in plan.get("Changes") or [])
    lines += ["", f"刪除 {count['Remove']} 項、取代 {replaced} 項。"]
    lines.append("匯入只是交給 CloudFormation 管理，資源設定和資料都不變。" if kind == "import"
                 else "保留原本每天一次的快照（7 份），另外增加每小時一次。")
    if kind == "improve" and any(c["ResourceChange"]["LogicalResourceId"] == "BackupBucket" for c in plan["Changes"]):
        lines.append("S3 儲存庫會更新備份刪除的直接通知設定，存檔不受影響。")
    lines.append("檢查結果：" + ("不可執行，" + "；".join(bad) if bad else "可以執行，請 R1 確認。"))
    return mask("\n".join(lines)), bad


def plan(args):
    stack = get_stack()
    status = stack["StackStatus"] if stack else None
    name = f"r4-{args.step}-{datetime.now(timezone.utc):%Y%m%d%H%M%S}"
    command = ["cloudformation", "create-change-set", "--stack-name", STACK, "--change-set-name", name,
               "--template-body", f"file://{TEMPLATES[args.step]}", "--capabilities", "CAPABILITY_NAMED_IAM"]
    if args.step == "import":
        if args.topic_arn is not None:
            raise RuntimeError("--topic-arn 只能用在 plan improve")
        if status not in (None, "REVIEW_IN_PROGRESS"):
            raise RuntimeError(f"stack {STACK} 已存在（{status}），不能再匯入一次")
        found = require_same()
        values = {"<BACKUP_POLICY_ARN>": found["policy"]["Arn"], "<BACKUP_BUCKET>": found["backup"],
                  "<MEDIA_BUCKET>": found["media"], "<SNAPSHOT_POLICY_ID>": found["dlm"]}
        text = RESOURCES.read_text()
        for key, value in values.items():
            text = text.replace(key, value)
        command += ["--change-set-type", "IMPORT", "--resources-to-import", json.dumps(json.loads(text))]
        parameters = [parameter("BackupBucketName", found["backup"]), parameter("MediaBucketName", found["media"]),
                      parameter("SnapshotRoleArn", found["snapshot_role"]), parameter("VolumeNameTag", VOLUME)]
    else:
        if status not in READY:
            raise RuntimeError(f"要先完成匯入。目前 stack 狀態：{status or '不存在'}")
        old = {p["ParameterKey"] for p in stack["Parameters"]}
        if "SnapshotRoleArn" not in old:
            raise RuntimeError(f"{STACK} 不是由匯入建立的 stack，已停止")
        require_same(improved=bool(stack.get("Outputs")))
        start = datetime.now(timezone.utc) + timedelta(minutes=30)
        new = {} if "HourlySnapshotStart" in old else {"HourlySnapshotStart": start.strftime("%H:%M")}
        if args.topic_arn is not None:
            new["BackupDeleteTopicArn"] = args.topic_arn
        command += ["--change-set-type", "UPDATE"]
        parameters = [parameter(k) for k in sorted(old - set(new))] + [parameter(k, v) for k, v in new.items()]
    aws(*command, "--parameters", json.dumps(parameters))
    result = wait_change_set(name)
    if result["Status"] == "FAILED":
        raise RuntimeError(f"變更集產生失敗，資源沒有改變：{mask(result.get('StatusReason', ''))}")
    text, bad = summary(result, args.step, name)
    print(f"\n----- 複製以下內容到 Slack -----\n{text}\n----- 到這裡為止 -----\n")
    if bad:
        raise RuntimeError("這個變更集不可執行")
    print(f"[INFO] 還沒有改變任何資源。R1 同意後執行：\n  python3 {Path(__file__).name} apply {name}")


def drift(_args):
    started = aws("cloudformation", "detect-stack-drift", "--stack-name", STACK)["StackDriftDetectionId"]
    while True:
        state = aws("cloudformation", "describe-stack-drift-detection-status", "--stack-drift-detection-id", started)
        if state["DetectionStatus"] != "DETECTION_IN_PROGRESS":
            break
        time.sleep(POLL)
    if state["DetectionStatus"] == "DETECTION_FAILED":
        print(f"[WARN] 部分資源無法偵測：{mask(state.get('DetectionStatusReason', ''))}")
    words = {"IN_SYNC": "一致", "MODIFIED": "不同", "DELETED": "已刪除", "NOT_CHECKED": "不支援偵測"}
    found = {r["LogicalResourceId"]: r for r in aws("cloudformation", "describe-stack-resource-drifts",
                                                    "--stack-name", STACK)["StackResourceDrifts"]}
    changed = False
    for key, label in NAMES.items():
        item = found.get(key, {})
        state = item.get("StackResourceDriftStatus", "NOT_CHECKED")
        print(f"  {label}：{words.get(state, state)}")
        for d in item.get("PropertyDifferences") or []:
            print(mask(f"    {d['PropertyPath']}：範本 {d['ExpectedValue']}，現況 {d['ActualValue']}"))
        changed |= state in ("MODIFIED", "DELETED")
    if changed:
        raise RuntimeError("範本和現況不同。先不要執行下一步，請由 R4 確認")
    print("[OK] 沒有發現差異")


def apply(args):
    match = re.fullmatch(r"r4-(import|improve)-\d{14}", args.name)
    if not match:
        raise RuntimeError("變更集名稱不正確，請用 plan 顯示的名稱")
    kind = match[1]
    result = wait_change_set(args.name)
    if result.get("ExecutionStatus") != "AVAILABLE":
        raise RuntimeError(f"這個變更集不能執行：{result.get('ExecutionStatus')}")
    text, bad = summary(result, kind, args.name)
    print(text)
    if bad:
        raise RuntimeError("這個變更集不可執行，沒有改變任何資源")
    # Settings may have changed since the plan was reviewed.
    stack = get_stack()
    require_same(improved=bool(stack.get("Outputs")))
    if not sys.stdin.isatty():
        raise RuntimeError("需要由人在互動式終端機確認")
    if input("\nR1 已在 Slack 確認這個變更集，輸入 yes 才會執行：").strip() != "yes":
        print("[INFO] 已取消，沒有改變任何資源")
        return
    aws("cloudformation", "execute-change-set", "--stack-name", STACK, "--change-set-name", args.name)
    time.sleep(POLL)
    while (status := get_stack()["StackStatus"]).endswith("_IN_PROGRESS"):
        print(f"  {status}")
        time.sleep(POLL)
    if status != ("IMPORT_COMPLETE" if kind == "import" else "UPDATE_COMPLETE"):
        for event in aws("cloudformation", "describe-stack-events", "--stack-name", STACK)["StackEvents"]:
            if event["ResourceStatus"].endswith("_FAILED"):
                print(mask(f"  {event['LogicalResourceId']}：{event.get('ResourceStatusReason', '')}"))
        raise RuntimeError(f"沒有成功：{status}")
    print(f"[OK] {status}\n\n執行後檢查：")
    require_same(improved=kind == "improve")
    drift(args)
    print("\n最後請執行 python3 verify-r4.py，確認備份照常產生")


def main():
    parser = argparse.ArgumentParser(description="把現有的 R4 資源交給 CloudFormation 管理")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="比對現況和範本（只查詢）").set_defaults(run=check)
    step = commands.add_parser("plan", help="只產生變更集與 Slack 摘要，不改變資源")
    step.add_argument("step", choices=["import", "improve"])
    step.add_argument("--topic-arn", help="R5 的標準 SNS 主題，只用在 improve；空字串表示關閉")
    step.set_defaults(run=plan)
    execute = commands.add_parser("apply", help="執行 R1 確認過的變更集")
    execute.add_argument("name")
    execute.set_defaults(run=apply)
    commands.add_parser("drift", help="偵測範本和現況的差異").set_defaults(run=drift)
    args = parser.parse_args()
    try:
        args.run(args)
    except (KeyboardInterrupt, EOFError):
        sys.exit("\n[INFO] 已中斷。若已輸入 yes，請到 CloudFormation 確認目前狀態")
    except KeyError as error:
        sys.exit(f"[ERROR] AWS 的回應缺少 {error}，已停止")
    except RuntimeError as error:
        sys.exit(f"[ERROR] {error}")


if __name__ == "__main__":
    main()
