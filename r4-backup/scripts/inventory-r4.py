#!/usr/bin/env python3
"""List the current R4 resources (read-only). Run in CloudShell:

  python3 inventory-r4.py

Used to decide how to bring the existing resources under CloudFormation.
Only get-*, list-*, describe-* and head-* calls are possible: aws() refuses
anything else. Account IDs, IP addresses and e-mail addresses are masked.
The output still contains bucket and resource names: do not post it publicly.
"""
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone

REGION = "ap-southeast-2"
ROLE = "luanti-ec2-role"
POLICY = "luanti-s3-backup-policy"
HOST, VOLUME = "luanti-server", "luanti-server-ebs"
BACKUP, MEDIA = "luanti-world-backup-", "luanti-media-"
TAIPEI = timezone(timedelta(hours=8))
UNSET = re.compile(r"NoSuch\w*|\w*NotFound\w*|NoSuchEntity|does not exist")
# Types that the R4 template would import; GetTemplateSummary says which ones can be.
TYPES = {"Bucket": "AWS::S3::Bucket", "BucketPolicy": "AWS::S3::BucketPolicy",
         "Role": "AWS::IAM::Role", "Profile": "AWS::IAM::InstanceProfile",
         "Policy": "AWS::IAM::ManagedPolicy", "Snapshots": "AWS::DLM::LifecyclePolicy"}


class AwsError(Exception):
    pass


def aws(service, action, *args):
    if not action.startswith(("get-", "list-", "describe-", "head-")):
        raise AssertionError(f"not read-only: {action}")
    result = subprocess.run(["aws", service, action, *args, "--region", REGION, "--output", "json"],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise AwsError(result.stderr.strip())
    return json.loads(result.stdout) if result.stdout.strip() else {}


def mask(text):
    text = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "<EMAIL>", str(text))
    text = re.sub(r"(?<!\d)\d{12}(?!\d)", "<ACCOUNT_ID>", text)
    text = re.sub(r"(?<![\d.])(?!0\.0\.0\.0)\d{1,3}(?:\.\d{1,3}){3}(?![\d.])", "<IP>", text)
    return re.sub(r"(?i)(?<![0-9a-f:])(?:[0-9a-f]{1,4}:){3,7}[0-9a-f]{0,4}(?![0-9a-f:])", "<IP>", text)


def say(label, value):
    if isinstance(value, bool):
        value = "是" if value else "否"
    print(mask(f"- {label}：{value}"))


def ask(label, function):
    """Print one line; an unset value and a failed call must look different."""
    try:
        value = function()
        say(label, "無" if value in (None, "", [], {}) else value)
        return value
    except AwsError as error:
        code = re.search(r"\((\w+)\)", str(error))
        code = code.group(1) if code else "指令失敗"
        say(label, "未設定" if UNSET.search(str(error)) else f"查不到（{code}）")
    except (KeyError, IndexError, TypeError) as error:
        say(label, f"查不到（回應缺少 {error}）")
    return None


def tags(items):
    return "、".join(f"{t['Key']}={t['Value']}" for t in items or [])


def when(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def show(text):
    return when(text).astimezone(TAIPEI).strftime("%Y-%m-%d %H:%M")


def title(text):
    print(f"\n## {text}\n")


def managed(physical_id):
    def find():
        try:
            found = aws("cloudformation", "describe-stack-resources", "--physical-resource-id", physical_id)
            return "已由 stack 管理：" + found["StackResources"][0]["StackName"]
        except AwsError as error:
            if "does not exist" in str(error):
                return "沒有 stack 管理"
            raise
    ask("CloudFormation", find)


def compact(document):
    return json.dumps(document, ensure_ascii=False, separators=(",", ":"))


def bucket_report(name):
    s3 = lambda action, *more: aws("s3api", action, "--bucket", name, *more)
    ask("版本控制", lambda: s3("get-bucket-versioning").get("Status", "未啟用"))
    ask("生命週期", lambda: compact(s3("get-bucket-lifecycle-configuration")["Rules"]))
    ask("加密", lambda: "、".join(r["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"] for r in
        s3("get-bucket-encryption")["ServerSideEncryptionConfiguration"]["Rules"]))
    ask("標籤", lambda: tags(s3("get-bucket-tagging")["TagSet"]))
    ask("封鎖公開存取", lambda: "、".join(f"{k}={v}" for k, v in
        s3("get-public-access-block")["PublicAccessBlockConfiguration"].items()))
    ask("是否公開", lambda: s3("get-bucket-policy-status")["PolicyStatus"]["IsPublic"])
    ask("桶政策", lambda: compact(json.loads(s3("get-bucket-policy")["Policy"])["Statement"]))
    ask("事件通知", lambda: "、".join(s3("get-bucket-notification-configuration")))
    managed(name)


def backups(name):
    items = [o for o in aws("s3api", "list-objects-v2", "--bucket", name, "--prefix", "backups/")
             .get("Contents") or [] if o["Size"]]
    if not items:
        return "沒有備份"
    items.sort(key=lambda o: o["LastModified"])
    now = datetime.now(timezone.utc)
    recent = sum(now - when(o["LastModified"]) <= timedelta(minutes=20) for o in items)
    total = sum(o["Size"] for o in items) / 1e6
    return (f"{len(items)} 份共 {total:.0f} MB，最早 {show(items[0]['LastModified'])}，"
            f"最新 {show(items[-1]['LastModified'])}（{items[-1]['Size'] / 1e6:.1f} MB），近 20 分鐘 {recent} 份")


def main():
    print("# R4 現有資源盤點（只讀）\n")
    say("時間", datetime.now(TAIPEI).strftime("%Y-%m-%d %H:%M") + "（台灣時間）")
    print("- 內容含資源名稱，請只私下傳，不要貼到公開 Issue")

    title("帳號")
    ask("整個帳號的封鎖公開存取", lambda: "、".join(f"{k}={v}" for k, v in aws(
        "s3control", "get-public-access-block", "--account-id",
        aws("sts", "get-caller-identity")["Account"])["PublicAccessBlockConfiguration"].items()))
    ask("現有 stack", lambda: "、".join(f"{s['StackName']}（{s['StackStatus']}）" for s in
        aws("cloudformation", "describe-stacks")["Stacks"]))

    names = ask("相關的桶", lambda: "、".join(b["Name"] for b in aws("s3api", "list-buckets")["Buckets"]
                                         if b["Name"].startswith((BACKUP, MEDIA)))) or ""
    for name in filter(None, names.split("、")):
        title(("S3 儲存庫 " if name.startswith(BACKUP) else "S3 媒體庫 ") + name)
        bucket_report(name)
        if name.startswith(BACKUP):
            ask("存檔備份", lambda: backups(name))
            ask("刪除標記", lambda: f"{sum(m['IsLatest'] for m in aws('s3api', 'list-object-versions', '--bucket', name, '--prefix', 'backups/').get('DeleteMarkers') or [])} 個檔案目前是被刪除狀態")

    title(f"主機角色 {ROLE}")
    ask("信任對象", lambda: compact(aws("iam", "get-role", "--role-name", ROLE)["Role"]["AssumeRolePolicyDocument"]))
    ask("標籤", lambda: tags(aws("iam", "list-role-tags", "--role-name", ROLE)["Tags"]))
    ask("附加的政策", lambda: "、".join(p["PolicyName"] for p in aws(
        "iam", "list-attached-role-policies", "--role-name", ROLE)["AttachedPolicies"]))
    ask("內嵌政策", lambda: "、".join(aws("iam", "list-role-policies", "--role-name", ROLE)["PolicyNames"]))
    ask("執行個體設定檔", lambda: "、".join(p["InstanceProfileName"] for p in aws(
        "iam", "list-instance-profiles-for-role", "--role-name", ROLE)["InstanceProfiles"]))
    managed(ROLE)

    title(f"備份政策 {POLICY}")

    def policy():
        found = [p for p in aws("iam", "list-policies", "--scope", "Local")["Policies"] if p["PolicyName"] == POLICY]
        if not found:
            return None
        version = aws("iam", "get-policy-version", "--policy-arn", found[0]["Arn"],
                      "--version-id", found[0]["DefaultVersionId"])["PolicyVersion"]["Document"]
        return f"路徑 {found[0]['Path']}，附加 {found[0]['AttachmentCount']} 處，內容 {compact(version['Statement'])}"
    ask("政策", policy)

    title("主機與磁碟")

    def host():
        found = [i for r in aws("ec2", "describe-instances", "--filters", f"Name=tag:Name,Values={HOST}",
                                "Name=instance-state-name,Values=pending,running,stopping,stopped")["Reservations"]
                 for i in r["Instances"]]
        return "；".join(
            f"{i['InstanceId']} {i['State']['Name']}，{i['InstanceType']}，設定檔 "
            f"{i.get('IamInstanceProfile', {}).get('Arn', '無').split('/')[-1]}，磁碟 "
            + "、".join(f"{b['Ebs']['VolumeId']}（{b['DeviceName']}，刪主機時一起刪除：{'是' if b['Ebs']['DeleteOnTermination'] else '否'}）"
                       for b in i["BlockDeviceMappings"]) for i in found)
    ask("主機", host)
    volumes = []

    def volume():
        volumes.extend(aws("ec2", "describe-volumes", "--filters", f"Name=tag:Name,Values={VOLUME}")["Volumes"])
        return "；".join(f"{v['VolumeId']} {v['VolumeType']} {v['Size']} GiB，加密：{'是' if v['Encrypted'] else '否'}，"
                        f"{v['State']}，標籤 {tags(v.get('Tags'))}" for v in volumes)
    ask("磁碟", volume)

    def snapshots():
        found = sorted((s for v in volumes for s in aws(
            "ec2", "describe-snapshots", "--owner-ids", "self", "--filters",
            f"Name=volume-id,Values={v['VolumeId']}")["Snapshots"]), key=lambda s: s["StartTime"], reverse=True)
        auto = sum(any(t["Key"] == "aws:dlm:lifecycle-policy-id" for t in s.get("Tags") or []) for s in found)
        return found and f"共 {len(found)} 份（排程 {auto} 份），最近：" + "、".join(
            f"{show(s['StartTime'])} {s['State']}" for s in found[:3])
    ask("快照", snapshots)

    title("快照排程（DLM）")
    policies = []

    def dlm():
        policies.extend(aws("dlm", "get-lifecycle-policies")["Policies"])
        return f"{len(policies)} 個"
    ask("政策數量", dlm)
    for item in policies:
        def detail():
            found = aws("dlm", "get-lifecycle-policy", "--policy-id", item["PolicyId"])["Policy"]
            body = found["PolicyDetails"]
            return (f"{found['State']}，{found.get('Description', '')}，角色 {found['ExecutionRoleArn'].split('/')[-1]}，"
                    f"目標 {tags(body.get('TargetTags'))}，排程 "
                    + compact([{k: s.get(k) for k in ("Name", "CreateRule", "RetainRule", "CopyTags")}
                               for s in body.get("Schedules") or []]))
        ask(item["PolicyId"], detail)
        managed(item["PolicyId"])

    title("AWS Config")
    ask("記錄器", lambda: "、".join(
        f"{r['name']}（{'記錄中' if r['recording'] else '已停止'}）" for r in
        aws("configservice", "describe-configuration-recorder-status")["ConfigurationRecordersStatus"]))
    ask("傳送通道", lambda: "、".join(c["name"] for c in
                                  aws("configservice", "describe-delivery-channels")["DeliveryChannels"]))

    title("能不能匯入 CloudFormation")
    template = {"Resources": {k: {"Type": t, "DeletionPolicy": "Retain"} for k, t in TYPES.items()}}

    def importable():
        found = {r["ResourceType"]: r["ResourceIdentifiers"] for r in aws(
            "cloudformation", "get-template-summary", "--template-body", json.dumps(template)
        ).get("ResourceIdentifierSummaries") or []}
        if not found:
            raise KeyError("ResourceIdentifierSummaries")
        return "；".join(f"{t} " + (f"可以，識別欄位 {'、'.join(found[t])}" if t in found else "不行")
                        for t in TYPES.values())
    ask("資源類型", importable)


if __name__ == "__main__":
    main()
