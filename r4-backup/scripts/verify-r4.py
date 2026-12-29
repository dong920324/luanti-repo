#!/usr/bin/env python3
"""Read-only acceptance check for T07-T11. Prints Markdown to paste into an Issue.

  python3 verify-r4.py          check from CloudShell
  python3 verify-r4.py --host   also look for keys and the timer on the host (SSM Run Command)

The report contains no account ID, bucket name or resource ID.
Exit code: 0 no failure, 1 at least one failure.
"""
import argparse
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

REGION = "ap-southeast-2"
STACK = "luanti-r4-storage"
ROLE = "luanti-ec2-role"
VOLUME = "luanti-server-ebs"
SNAPSHOTS = "luanti-r4-ebs-snapshot-policy"
TAIPEI = timezone(timedelta(hours=8))
PASS, FAIL, TODO = "通過", "未通過", "待確認"
rows = []
# What the host role must not be able to do.
FORBIDDEN = (("s3:PutObject", "other/x"), ("s3:GetObject", "backups/x"), ("s3:GetObjectVersion", "backups/x"),
             ("s3:DeleteObject", "backups/x"), ("s3:DeleteObjectVersion", "backups/x"))

# Prints only counts and states, never the content of a file.
HOST_CHECK = r"""
n=0
for f in /root/.aws/credentials /home/*/.aws/credentials; do [ -e "$f" ] && n=$((n+1)); done
k=$(grep -rIlE '(AKIA|ASIA)[A-Z0-9]{16}' /etc/environment /etc/systemd/system /usr/local/sbin /usr/local/bin /opt/luanti/config /root/.aws /root/.bash_history /home 2>/dev/null | wc -l)
echo "keys=$((n+k))"
echo "timer=$(systemctl is-active luanti-r4-backup.timer)"
echo "result=$(systemctl show -p Result --value luanti-r4-backup.service)"
"""


class AwsError(Exception):
    pass


def aws(*args):
    result = subprocess.run(["aws", *args, "--region", REGION, "--output", "json"],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise AwsError(result.stderr.strip())
    return json.loads(result.stdout) if result.stdout.strip() else {}


def add(task, item, ok, detail=""):
    state = ok if isinstance(ok, str) else (PASS if ok else FAIL)
    rows.append((task, item, state, detail))


def check(task, item):
    """Run a check now; a call that errors becomes an 'unknown' row, not a pass."""
    def wrap(function):
        try:
            function()
        except AwsError as error:
            code = str(error).split("(")[-1].split(")")[0] if "(" in str(error) else "指令失敗"
            add(task, item, TODO, f"無法查詢：{code}")
        except (KeyError, IndexError, TypeError) as error:
            add(task, item, TODO, f"回應內容不完整：{type(error).__name__}")
    return wrap


def when(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def show(moment):
    return moment.astimezone(TAIPEI).strftime("%m/%d %H:%M")


def http_status(url):
    try:
        with urllib.request.urlopen(url, timeout=15) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError:
        return None


def as_list(value):
    return value if isinstance(value, list) else [value]


def matches(statement, action, resource):
    """Does a policy statement cover this action on this resource? Conditions are ignored."""
    def hit(patterns, value, flags=0):
        return any(re.fullmatch(re.escape(p).replace(r"\*", ".*").replace(r"\?", "."), value, flags)
                   for p in as_list(patterns))
    if "Action" in statement:
        action_hit = hit(statement["Action"], action, re.I)
    else:
        action_hit = not hit(statement["NotAction"], action, re.I)
    if "Resource" in statement:
        return action_hit and hit(statement["Resource"], resource)
    return action_hit and not hit(statement["NotResource"], resource)


def role_statements(bucket):
    """Statements of every policy on the role, and the Allows of the bucket policy.

    The IAM simulator is not used: it also applies organization policies, and can
    then answer "denied" for everything without saying why.
    """
    documents = []
    for item in aws("iam", "list-attached-role-policies", "--role-name", ROLE)["AttachedPolicies"]:
        version = aws("iam", "get-policy", "--policy-arn", item["PolicyArn"])["Policy"]["DefaultVersionId"]
        documents.append(aws("iam", "get-policy-version", "--policy-arn", item["PolicyArn"],
                             "--version-id", version)["PolicyVersion"]["Document"])
    for name in aws("iam", "list-role-policies", "--role-name", ROLE)["PolicyNames"]:
        documents.append(aws("iam", "get-role-policy", "--role-name", ROLE,
                             "--policy-name", name)["PolicyDocument"])
    own = [st for d in documents for st in as_list(d["Statement"])]
    try:
        policy = json.loads(aws("s3api", "get-bucket-policy", "--bucket", bucket)["Policy"])
    except AwsError as error:
        if "NoSuchBucketPolicy" not in str(error):
            raise
        return own, []
    # The principal is ignored, so an Allow for someone else is reported too.
    return own, [st for st in as_list(policy["Statement"]) if st["Effect"] == "Allow"]


def find_resources():
    """Names from the stack outputs, or found by name if the stack does not have them yet."""
    keys = ("BackupBucketName", "MediaBucketName", "SnapshotPolicyId")
    try:
        stack = aws("cloudformation", "describe-stacks", "--stack-name", STACK)["Stacks"][0]
    except AwsError as error:
        if "does not exist" not in str(error):
            raise
        stack = {}
    out = {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs") or []}
    if all(k in out for k in keys):
        return [out[k] for k in keys]
    buckets = [b["Name"] for b in aws("s3api", "list-buckets")["Buckets"]]
    policies = [p["PolicyId"] for p in aws("dlm", "get-lifecycle-policies")["Policies"]
                if p.get("Description") == SNAPSHOTS]
    found = [[b for b in buckets if b.startswith("luanti-world-backup-")],
             [b for b in buckets if b.startswith("luanti-media-")], policies]
    for label, items in zip(("S3 儲存庫", "S3 媒體庫", "快照排程"), found):
        if len(items) != 1:
            raise AwsError(f"{label}應該剛好 1 個，實際找到 {len(items)} 個")
    return [items[0] for items in found]


def main():
    parser = argparse.ArgumentParser(description="唯讀驗收 T07～T11")
    parser.add_argument("--host", action="store_true", help="另外用 SSM 在主機上做唯讀檢查")
    args = parser.parse_args()
    now = datetime.now(timezone.utc)

    try:
        bucket, media, policy = find_resources()
    except AwsError as error:
        sys.exit(f"[ERROR] {error}")
    host = {}

    @check("T07", "主機掛上備份角色")
    def _():
        volumes = aws("ec2", "describe-volumes", "--filters",
                      f"Name=tag:Name,Values={VOLUME}")["Volumes"]
        attached = [a["InstanceId"] for v in volumes for a in v.get("Attachments") or []]
        if len(volumes) != 1 or len(attached) != 1:
            add("T07", "主機掛上備份角色", FAIL, f"有標籤的磁碟 {len(volumes)} 顆、掛載 {len(attached)} 顆，應各為 1")
            return
        host["id"], host["volume"] = attached[0], volumes[0]["VolumeId"]
        links = aws("ec2", "describe-iam-instance-profile-associations", "--filters",
                    f"Name=instance-id,Values={host['id']}")["IamInstanceProfileAssociations"]
        names = [l["IamInstanceProfile"]["Arn"].split("/")[-1] for l in links if l["State"] == "associated"]
        roles = [r["RoleName"] for n in names for r in
                 aws("iam", "get-instance-profile", "--instance-profile-name", n)["InstanceProfile"]["Roles"]]
        add("T07", "主機掛上備份角色", roles == [ROLE])

    @check("T07", "角色只能寫入備份前綴")
    def _():
        own, extra = role_statements(bucket)

        def granted(action, key, statements):
            return any(matches(st, action, f"arn:aws:s3:::{bucket}/{key}") for st in statements)
        allow = [st for st in own if st["Effect"] == "Allow"]
        deny = [st for st in own if st["Effect"] == "Deny"]
        write = granted("s3:PutObject", "backups/luanti-world-x", allow) \
            and not granted("s3:PutObject", "backups/luanti-world-x", deny)
        # A Deny or a Condition is not accepted as an excuse: any matching Allow fails.
        extras = [f"{a}（{k}）" for a, k in FORBIDDEN if granted(a, k, allow + extra)]
        detail = "已比對角色的所有政策"
        if not write:
            detail = "政策沒有允許寫入備份前綴"
        elif extras:
            detail = "多出的權限：" + "、".join(extras)
        add("T07", "角色只能寫入備份前綴", write and not extras, detail)

    if args.host:
        @check("T07", "主機上沒有金鑰")
        def _():
            if "id" not in host:
                add("T07", "主機上沒有金鑰", TODO, "找不到主機")
                return
            sent = aws("ssm", "send-command", "--instance-ids", host["id"], "--document-name", "AWS-RunShellScript",
                       "--comment", "R4 read-only check", "--parameters",
                       json.dumps({"commands": [HOST_CHECK]}))["Command"]["CommandId"]
            result = {"Status": "Pending"}
            for _ in range(24):
                time.sleep(5)
                try:
                    result = aws("ssm", "get-command-invocation", "--command-id", sent, "--instance-id", host["id"])
                except AwsError as error:
                    if "InvocationDoesNotExist" not in str(error):
                        raise
                if result["Status"] not in ("Pending", "InProgress", "Delayed"):
                    break
            if result["Status"] != "Success":
                add("T07", "主機上沒有金鑰", TODO, f"主機指令狀態 {result['Status']}")
                return
            info = dict(l.split("=", 1) for l in result["StandardOutputContent"].split() if "=" in l)
            add("T07", "主機上沒有金鑰", info["keys"] == "0", "已搜尋常見位置")
            add("T08", "主機備份排程", info["timer"] == "active" and info["result"] == "success",
                f"timer {info['timer']}、上次結果 {info['result']}")
    else:
        add("T07", "主機上沒有金鑰", TODO, "加上 `--host` 檢查")

    @check("T08", "版本控制")
    def _():
        add("T08", "版本控制", aws("s3api", "get-bucket-versioning", "--bucket", bucket).get("Status") == "Enabled")

    @check("T08", "S3 儲存庫不公開")
    def _():
        block = aws("s3api", "get-public-access-block", "--bucket", bucket)["PublicAccessBlockConfiguration"]
        add("T08", "S3 儲存庫不公開", len(block) == 4 and all(block.values()))

    @check("T08", "定時備份")
    def _():
        listing = aws("s3api", "list-objects-v2", "--bucket", bucket, "--prefix", "backups/luanti-world-")
        times = sorted(when(o["LastModified"]) for o in listing.get("Contents") or [])
        if not times:
            add("T08", "定時備份", FAIL, "還沒有存檔")
            return
        age = int((now - times[-1]).total_seconds() // 60)
        recent = sum(now - t <= timedelta(minutes=20) for t in times)
        add("T08", "定時備份", age <= 10 and recent >= 3,
            f"共 {len(times)} 份，最新 {show(times[-1])}（{max(age, 0)} 分鐘前），近 20 分鐘 {recent} 份")

    @check("T09", "快照排程")
    def _():
        found = aws("dlm", "get-lifecycle-policy", "--policy-id", policy)["Policy"]
        add("T09", "快照排程", found["State"] == "ENABLED",
            "；".join(f"每 {s['CreateRule']['Interval']} 小時、保留 {s['RetainRule']['Count']} 份"
                     for s in found["PolicyDetails"]["Schedules"]))

    @check("T09", "已有完成的快照")
    def _():
        if "volume" not in host:
            add("T09", "已有完成的快照", TODO, "找不到主機磁碟")
            return
        done = [s for s in aws("ec2", "describe-snapshots", "--owner-ids", "self", "--filters",
                               f"Name=volume-id,Values={host['volume']}")["Snapshots"] if s["State"] == "completed"]
        auto = [s for s in done if any(t["Key"] == "aws:dlm:lifecycle-policy-id" and t["Value"] == policy
                                       for t in s.get("Tags") or [])]
        add("T09", "已有完成的快照", bool(done), f"排程 {len(auto)} 份、手動 {len(done) - len(auto)} 份")
        add("T09", "排程已自動產生快照", True if auto else TODO, "" if auto else "等排程第一次執行")

    @check("T10", "S3 媒體庫與主機同區域")
    def _():
        place = aws("s3api", "get-bucket-location", "--bucket", media)["LocationConstraint"]
        add("T10", "S3 媒體庫與主機同區域", place == REGION, REGION)

    base = f"https://{media}.s3.{REGION}.amazonaws.com/"
    index, listing = http_status(base + "media/index.mth"), http_status(base)
    add("T10", "媒體可公開下載", TODO if index is None else index == 200, f"HTTP {index}")
    add("T10", "S3 媒體庫不能列出檔案", TODO if listing is None else listing == 403, f"HTTP {listing}")
    add("T10", "玩家從 S3 媒體庫下載材質", TODO, "用客戶端紀錄佐證")

    @check("T11", "生命週期規則")
    def _():
        rules = aws("s3api", "get-bucket-lifecycle-configuration", "--bucket", bucket)["Rules"]
        moves = [t for r in rules if r["Status"] == "Enabled" for t in r.get("Transitions") or []]
        add("T11", "生命週期規則", bool(moves), "、".join(f"{t['Days']} 天後轉 {t['StorageClass']}" for t in moves))

    @check("E4", "刪除直接通知")
    def _():
        topics = aws("s3api", "get-bucket-notification-configuration", "--bucket", bucket).get("TopicConfigurations")
        on = any("s3:ObjectRemoved:DeleteMarkerCreated" in t["Events"] for t in topics or [])
        add("E4", "刪除直接通知", True if on else TODO, "已設定，收信要另外實測" if on else "尚未啟用，等 R5 的 SNS 主題")

    print(f"### R4 驗收紀錄\n\n檢查時間：{now.astimezone(TAIPEI):%Y-%m-%d %H:%M}（台灣時間）\n")
    print("| 任務 | 檢查項目 | 結果 | 說明 |\n|---|---|---|---|")
    for row in sorted(rows, key=lambda r: (r[0][0] != "T", r[0])):
        print("| " + " | ".join(row) + " |")
    count = {s: sum(r[2] == s for r in rows) for s in (PASS, FAIL, TODO)}
    print("\n" + "、".join(f"{s} {n} 項" for s, n in count.items()))
    sys.exit(1 if count[FAIL] else 0)


if __name__ == "__main__":
    main()
