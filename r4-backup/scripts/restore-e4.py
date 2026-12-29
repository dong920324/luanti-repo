#!/usr/bin/env python3
"""E4 semi-automatic restore: undo a normal delete in the versioned backup bucket.

usage: python3 restore-e4.py BUCKET [--prefix backups/]

The script finds deleted objects and the version that can be restored, shows
the plan, and stops. Only after a person types "yes" does it remove the delete
markers it listed. It never deletes an object version, and changes nothing if
the bucket no longer matches the plan. Needs the AWS CLI and an interactive
terminal.
"""
import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone

TAIPEI = timezone(timedelta(hours=8))


def aws(*args):
    result = subprocess.run(["aws", "s3api", *args, "--output", "json"],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "aws command failed")
    return json.loads(result.stdout) if result.stdout.strip() else {}


def parse_time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def show_time(moment):
    return moment.astimezone(TAIPEI).strftime("%Y-%m-%d %H:%M:%S") + " (UTC+8)"


def find_deleted(bucket, prefix):
    """Return one plan per object whose latest entry is a delete marker."""
    listing = aws("list-object-versions", "--bucket", bucket, "--prefix", prefix)
    versions, markers = {}, {}
    for item in listing.get("Versions") or []:
        versions.setdefault(item["Key"], []).append(item)
    for item in listing.get("DeleteMarkers") or []:
        markers.setdefault(item["Key"], []).append(item)

    plans = []
    for key, items in markers.items():
        latest = next((m for m in items if m["IsLatest"]), None)
        if latest is None:
            continue
        plan = {"key": key, "deleted": parse_time(latest["LastModified"]),
                "version": None, "markers": []}
        if key in versions:
            version = max(versions[key], key=lambda v: parse_time(v["LastModified"]))
            saved = parse_time(version["LastModified"])
            plan["version"] = {"id": version["VersionId"], "size": version["Size"],
                               "etag": version["ETag"], "saved": saved}
            # An object deleted twice has several markers on top of the version.
            plan["markers"] = sorted(
                m["VersionId"] for m in items if parse_time(m["LastModified"]) >= saved)
        plans.append(plan)
    return sorted(plans, key=lambda p: p["deleted"], reverse=True)


def choose(plans):
    """Ask for list numbers; return the chosen plans, or None if invalid."""
    answer = input("\n要復原哪幾個？輸入編號，用逗號分隔；直接按 Enter 取消：").strip()
    if not answer:
        return None
    try:
        numbers = sorted({int(part) for part in answer.split(",")})
    except ValueError:
        print("[ERROR] 編號格式不正確")
        return None
    if numbers[0] < 1 or numbers[-1] > len(plans):
        print("[ERROR] 沒有這個編號")
        return None
    chosen = [plans[n - 1] for n in numbers]
    if any(p["version"] is None for p in chosen):
        print("[ERROR] 選到沒有可用版本的檔案，無法用這個方法救回")
        return None
    return chosen


def restore(bucket, plan):
    """Remove the planned markers and return a list of problems (empty = OK)."""
    for marker in plan["markers"]:
        aws("delete-object", "--bucket", bucket, "--key", plan["key"],
            "--version-id", marker)
    head = aws("head-object", "--bucket", bucket, "--key", plan["key"])
    want = plan["version"]
    problems = []
    if head.get("VersionId") != want["id"]:
        problems.append("版本 ID 不符")
    if head.get("ContentLength") != want["size"]:
        problems.append("檔案大小不符")
    if head.get("ETag") != want["etag"]:
        problems.append("ETag 不符")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bucket")
    parser.add_argument("--prefix", default="backups/")
    args = parser.parse_args()
    if not sys.stdin.isatty():
        sys.exit("[ERROR] 需要由人在終端機確認，不能用管線或排程執行")

    plans = find_deleted(args.bucket, args.prefix)
    if not plans:
        print(f"[OK] {args.prefix} 底下沒有被刪除的檔案")
        return
    print(f"找到 {len(plans)} 個被刪除的檔案（最近刪除的在前）：")
    for number, plan in enumerate(plans, 1):
        print(f"\n{number}. {plan['key']}\n   刪除時間：{show_time(plan['deleted'])}")
        if plan["version"] is None:
            print("   可救回的版本：無")
        else:
            print(f"   可救回的版本：{show_time(plan['version']['saved'])}，"
                  f"{plan['version']['size']:,} bytes")

    chosen = choose(plans)
    if chosen is None:
        print("已取消，沒有做任何變更")
        sys.exit(1)

    print("\n準備復原：")
    for plan in chosen:
        print(f"- {plan['key']}\n  版本 {plan['version']['id']}，"
              f"移除 {len(plan['markers'])} 個刪除標記")
    print("請先確認這不是組員刻意刪除，而且 R6 已保留稽核紀錄。")
    if input("確認無誤請輸入 yes：").strip() != "yes":
        print("已取消，沒有做任何變更")
        sys.exit(1)

    current = {p["key"]: p for p in find_deleted(args.bucket, args.prefix)}
    if any(current.get(p["key"]) != p for p in chosen):
        sys.exit("[ERROR] S3 儲存庫的內容在確認期間改變了，沒有做任何變更。請重新執行")

    started = datetime.now(timezone.utc)
    rows, failed = [], False
    for plan in chosen:
        try:
            problems = restore(args.bucket, plan)
        except RuntimeError as error:
            print(f"[ERROR] {plan['key']}: {error}", file=sys.stderr)
            problems = ["指令失敗，請人工檢查目前狀態"]
        failed = failed or bool(problems)
        result = "、".join(problems) or "成功，版本 ID、大小、ETag 相符"
        print(f"[{'ERROR' if problems else 'OK'}] {plan['key']}：{result}")
        rows.append(f"| `{plan['key']}` | {show_time(plan['deleted'])} | "
                    f"{plan['version']['id'][:8]}… | {plan['version']['size']:,} | {result} |")

    print("\n--- 可貼到 Issue 的紀錄（不含桶名與帳號 ID）---\n")
    print(f"- 確認後開始：{show_time(started)}\n- 完成：{show_time(datetime.now(timezone.utc))}")
    print("- 檔案內容是否可讀：尚未檢查\n")
    print("| 檔案 | 刪除時間 | 版本 ID（前 8 碼） | 大小（bytes） | 結果 |")
    print("|---|---|---|---:|---|")
    print("\n".join(rows))
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        sys.exit(f"[ERROR] 沒有做任何變更：{error}")
    except (KeyboardInterrupt, EOFError):
        sys.exit("\n[ERROR] 已中斷。若已輸入 yes，請重新執行以確認目前狀態")
