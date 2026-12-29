#!/usr/bin/env python3
"""E5: restore the Luanti world to the last backup made before an incident.

Run in CloudShell (nothing has to be installed on the host):

  python3 restore-e5.py --before 10:42             restore
  python3 restore-e5.py --before 10:42 --dry-run   download and verify only
  python3 restore-e5.py --rollback                 undo the last restore

--before is when the damage STARTED, in Taipei time: "HH:MM" (today) or
"YYYY-MM-DD HH:MM". The game keeps running until a person types "yes".

The script picks the backup in S3, creates a 15-minute download link for that
one file, and sends itself to the host with SSM Run Command. The host role
needs no S3 read permission. If the restored world does not come up, the host
puts the previous world back by itself.
"""
import argparse
import base64
import contextlib
import fcntl
import gzip
import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tarfile
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

REGION = "ap-southeast-2"
STACK = "luanti-r4-storage"
INSTANCE_NAME = "luanti-server"
PREFIX = "backups/luanti-world-"
KEY_PATTERN = re.compile(r"backups/luanti-world-(\d{8}T\d{6}Z)\.tar\.gz")
LINK_SECONDS = 900
HOST_TIMEOUT = 1200
TAIPEI = timezone(timedelta(hours=8))

# Host side
CONTAINER = "luanti-server"
WORLD = Path("/opt/luanti/data/.minetest/worlds/world")
WORK = Path("/opt/luanti/restore-e5")
GAME_PORT = 30000
TIMER = "luanti-r4-backup.timer"
SERVICE = "luanti-r4-backup.service"
HEALTH_SECONDS = 90
RESULT_MARK = "E5RESULT "


def show_time(epoch):
    return datetime.fromtimestamp(epoch, TAIPEI).strftime("%Y-%m-%d %H:%M:%S")


def show_length(seconds):
    minutes, seconds = divmod(round(seconds), 60)
    return f"{minutes} 分 {seconds} 秒"


# ===================== host side (root, started by SSM) =====================

def run(*command, timeout=120):
    result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"{' '.join(command[:3])} 失敗：{detail[-300:]}")
    return result.stdout.strip()


def is_active(unit):
    return subprocess.run(["systemctl", "is-active", "--quiet", unit]).returncode == 0


def container_state():
    return json.loads(run("docker", "inspect", "-f", "{{json .State}}", CONTAINER))


def game_answers():
    """Do the first step of a client connection; True if the server replies."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(1)
        try:
            sock.connect(("127.0.0.1", GAME_PORT))
            sock.send(b"\x4f\x45\x74\x03\x00\x00\x00\x01")
            reply = sock.recv(1024)
            if len(reply) < 14 or reply[:4] != b"\x4f\x45\x74\x03":
                return False
            # Tell the server that this peer is leaving.
            sock.send(b"\x4f\x45\x74\x03" + reply[12:14] + b"\x00\x00\x03")
            return True
        except OSError:
            return False


def start_and_check():
    """Start the container; return the time at which players can connect."""
    run("docker", "start", CONTAINER)
    started = container_state()["StartedAt"]
    deadline = time.time() + HEALTH_SECONDS
    while time.time() < deadline:
        if game_answers():
            ready = time.time()
            time.sleep(3)
            state = container_state()
            # A changed start time means that it crashed and Docker restarted it.
            if state["Running"] and state["StartedAt"] == started and game_answers():
                return ready
            raise RuntimeError("伺服器啟動後又停止")
        time.sleep(0.5)
    raise RuntimeError(f"伺服器 {HEALTH_SECONDS} 秒內沒有回應連線")


def download(url, target, size, version):
    with urllib.request.urlopen(url, timeout=30) as response, open(target, "wb") as out:
        if response.headers.get("x-amz-version-id") != version:
            raise RuntimeError("下載到的版本與選定的版本不同")
        shutil.copyfileobj(response, out, 1 << 20)
    if target.stat().st_size != size:
        raise RuntimeError("下載的檔案大小不符")


def extract(archive, folder):
    """Unpack only plain files and folders below world/."""
    # Reading to the end checks the gzip checksum and gives the unpacked size.
    unpacked = 0
    with gzip.open(archive) as stream:
        while chunk := stream.read(1 << 20):
            unpacked += len(chunk)
    if shutil.disk_usage(folder).free < unpacked + (512 << 20):
        raise RuntimeError("主機磁碟空間不足")
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            parts = Path(member.name).parts
            if not parts or parts[0] != "world" or ".." in parts:
                raise RuntimeError(f"備份內有不該出現的路徑：{member.name}")
            target = folder.joinpath(*parts)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isreg():
                target.parent.mkdir(parents=True, exist_ok=True)
                with open(target, "xb") as out:
                    shutil.copyfileobj(tar.extractfile(member), out, 1 << 20)
            else:
                raise RuntimeError(f"備份內有不支援的檔案類型：{member.name}")


def check_world(world):
    """Check every database; return numbers a person can compare."""
    for name in ("world.mt", "map.sqlite"):
        if not (world / name).is_file():
            raise RuntimeError(f"備份缺少 {name}")
    facts = {"databases": [], "missing": []}
    for path in sorted(world.rglob("*.sqlite")):
        with contextlib.closing(sqlite3.connect(path)) as db:
            if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise RuntimeError(f"{path.name} 資料庫檢查失敗")
            facts["databases"].append(path.name)
            if path.name == "map.sqlite":
                facts["blocks"] = db.execute("SELECT count(*) FROM blocks").fetchone()[0]
            if path.name == "players.sqlite":
                facts["players"] = db.execute("SELECT count(*) FROM player").fetchone()[0]
    if not facts["blocks"]:
        raise RuntimeError(
            "備份的地圖是空的，表示備份時還沒有玩家登入過。請先讓一位玩家登入走動，"
            "等下一份備份完成（約 5 分鐘），再用那之後的時間執行")
    if WORLD.is_dir():
        facts["missing"] = sorted(p.name for p in WORLD.glob("*.sqlite")
                                  if not (world / p.name).exists())
    return facts


def copy_ownership(world):
    """The backup is owned by root; give it the owner and modes of the live world."""
    owner = WORLD.stat()
    for path in [world, *world.rglob("*")]:
        live = WORLD / path.relative_to(world)
        default = 0o750 if path.is_dir() else 0o640
        os.chown(path, owner.st_uid, owner.st_gid)
        path.chmod(live.stat().st_mode & 0o777 if live.exists() else default)


def clean_staged():
    for old in WORK.glob("staged-*"):
        shutil.rmtree(old)


def host_prepare(config):
    """Download and verify a backup next to the live world. Changes nothing live."""
    if not (WORLD / "world.mt").is_file():
        raise RuntimeError(f"找不到目前的世界：{WORLD}")
    mounts = json.loads(run("docker", "inspect", "-f", "{{json .Mounts}}", CONTAINER))
    if not any(m.get("Source") and Path(m["Source"]) in WORLD.parents for m in mounts):
        raise RuntimeError(f"容器 {CONTAINER} 沒有使用 {WORLD}")
    if WORK.stat().st_dev != WORLD.stat().st_dev:
        raise RuntimeError(f"{WORK} 與世界存檔不在同一個磁碟")
    clean_staged()
    folder = WORK / f"staged-{config['stamp']}"
    folder.mkdir()
    try:
        archive = folder / "backup.tar.gz"
        download(config["url"], archive, config["size"], config["version"])
        extract(archive, folder)
        archive.unlink()
        facts = check_world(folder / "world")
        copy_ownership(folder / "world")
        if config["dry_run"]:
            clean_staged()
        else:
            (folder / "verified").touch()
    except BaseException:
        clean_staged()
        raise
    facts["running"] = container_state()["Running"]
    return facts


def host_discard(config):
    clean_staged()
    return {}


def swap_world(new_world):
    """Stop the game, put new_world in place, start it. Undo everything on failure.

    The replaced world is moved to WORK/before-<time>/world and kept.
    """
    result = {"outcome": "failed"}
    keep = WORK / f"before-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    keep.mkdir()
    timer_was_active = is_active(TIMER)
    new_home = new_world.parent
    try:
        try:
            # Keep a scheduled backup from reading the world during the swap.
            if timer_was_active:
                run("systemctl", "stop", TIMER)
            # No check: this fails when the backup is not installed.
            subprocess.run(["systemctl", "stop", SERVICE], capture_output=True)
            result["stopping"] = time.time()
            run("docker", "stop", "-t", "60", CONTAINER)
            if container_state()["Running"]:
                raise RuntimeError("容器沒有停止")
            if WORLD.exists():
                WORLD.rename(keep / "world")
            new_world.rename(WORLD)
            result["ready"] = start_and_check()
            result["outcome"] = "restored"
            result["kept"] = keep.name
        except BaseException as error:
            # From here on, finishing the undo matters more than being stopped.
            for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
                signal.signal(number, signal.SIG_IGN)
            result["error"] = str(error) or type(error).__name__
            try:
                if (keep / "world").exists():
                    run("docker", "stop", "-t", "60", CONTAINER)
                    if WORLD.exists():
                        WORLD.rename(new_world)
                    (keep / "world").rename(WORLD)
                keep.rmdir()
                result["ready"] = start_and_check()
                result["outcome"] = "undone"
            except Exception as second:
                result["undo_error"] = str(second)
                result["kept"] = keep.name
    finally:
        if timer_was_active:
            with contextlib.suppress(Exception):
                run("systemctl", "start", TIMER)
        result["timer"] = is_active(TIMER)
    if result["outcome"] == "restored":
        shutil.rmtree(new_home, ignore_errors=True)
    return result


def host_apply(config):
    folder = WORK / f"staged-{config['stamp']}"
    if not (folder / "verified").is_file():
        raise RuntimeError("找不到已驗證的備份，請重新執行")
    result = swap_world(folder / "world")
    if result["outcome"] == "undone":
        clean_staged()
    return result


def host_find_kept(config):
    kept = sorted(p.parent.name for p in WORK.glob("before-*/world"))
    if not kept:
        raise RuntimeError("主機上沒有還原前保存的世界，沒有東西可以退回")
    world = WORK / kept[-1] / "world"
    return {"name": kept[-1], "running": container_state()["Running"],
            "last_change": max(p.stat().st_mtime for p in world.rglob("*"))}


def host_rollback(config):
    if not re.fullmatch(r"before-\d{8}T\d{6}Z", config["name"]):
        raise RuntimeError("名稱格式不正確")
    world = WORK / config["name"] / "world"
    if not world.is_dir():
        raise RuntimeError("找不到要退回的世界")
    return swap_world(world)


def host_backup(config):
    """Make a fresh backup so that the restored world is protected too."""
    run("systemctl", "start", SERVICE, timeout=330)
    return {"finished": time.time()}


HOST_ACTIONS = {"prepare": host_prepare, "discard": host_discard, "apply": host_apply,
                "find_kept": host_find_kept, "rollback": host_rollback,
                "backup": host_backup}


def host_main():
    def stop(number, frame):
        raise RuntimeError(f"收到停止訊號 {number}")
    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, stop)
    try:
        config = json.load(sys.stdin)
        os.umask(0o077)
        WORK.mkdir(mode=0o700, exist_ok=True)
        with open(WORK / "lock", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise RuntimeError("另一個 E5 還原正在執行") from None
            answer = HOST_ACTIONS[config["action"]](config)
    except Exception as error:
        answer = {"fatal": str(error) or type(error).__name__}
    print(RESULT_MARK + json.dumps(answer))


# ======================== operator side (CloudShell) ========================

def aws(*args):
    env = {**os.environ, "AWS_REGION": REGION, "AWS_DEFAULT_REGION": REGION,
           "AWS_PAGER": ""}
    result = subprocess.run(["aws", *args, "--output", "json"],
                            capture_output=True, text=True, env=env)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "aws 指令失敗")
    return result.stdout


def find_bucket():
    try:
        stack = json.loads(aws("cloudformation", "describe-stacks", "--stack-name", STACK))
    except RuntimeError as error:
        if "does not exist" not in str(error):
            raise
        stack = {"Stacks": [{}]}
    for output in stack["Stacks"][0].get("Outputs", []):
        if output["OutputKey"] == "BackupBucketName":
            return output["OutputValue"]
    # The existing bucket was made by hand, so it may not be in a stack yet.
    names = [b["Name"] for b in json.loads(aws("s3api", "list-buckets"))["Buckets"]
             if b["Name"].startswith("luanti-world-backup-")]
    if len(names) != 1:
        raise RuntimeError(f"找到 {len(names)} 個 S3 儲存庫，請用 --bucket 指定")
    return names[0]


def find_instance():
    found = json.loads(aws(
        "ec2", "describe-instances", "--filters",
        f"Name=tag:Name,Values={INSTANCE_NAME}", "Name=instance-state-name,Values=running",
        "--query", "Reservations[].Instances[].InstanceId"))
    if len(found) != 1:
        raise RuntimeError(f"找到 {len(found)} 台執行中的 {INSTANCE_NAME}，"
                           "請確認主機已開機，或用 --instance 指定")
    return found[0]


def parse_before(text):
    now = datetime.now(TAIPEI)
    for pattern in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%H:%M:%S", "%H:%M"):
        try:
            moment = datetime.strptime(text, pattern)
        except ValueError:
            continue
        if not pattern.startswith("%Y"):
            moment = moment.replace(year=now.year, month=now.month, day=now.day)
        moment = moment.replace(tzinfo=TAIPEI)
        if moment > now:
            raise argparse.ArgumentTypeError("這個時間還沒到；昨天的事故請連日期一起寫")
        return moment.timestamp()
    raise argparse.ArgumentTypeError('格式是 "HH:MM" 或 "YYYY-MM-DD HH:MM"（台灣時間）')


def find_backups(bucket, before):
    """Return backups finished before the incident, newest first, and hidden ones."""
    listing = json.loads(aws("s3api", "list-object-versions", "--bucket", bucket,
                             "--prefix", PREFIX) or "{}")
    usable, hidden = [], {}
    for item in listing.get("Versions") or []:
        match = KEY_PATTERN.fullmatch(item["Key"])
        # A backup starts at its stamp and is complete once it is in S3. One that
        # was still running when the damage started may contain some of it.
        saved = datetime.fromisoformat(item["LastModified"].replace("Z", "+00:00"))
        if not match or saved.timestamp() > before:
            continue
        taken = datetime.strptime(match[1], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        backup = {"key": item["Key"], "stamp": match[1], "size": item["Size"],
                  "version": item["VersionId"], "taken": taken.timestamp()}
        if item["IsLatest"]:
            usable.append(backup)
        else:
            hidden[item["Key"]] = backup
    usable.sort(key=lambda b: b["taken"], reverse=True)
    newest = usable[0]["taken"] if usable else 0
    return usable, [b for b in hidden.values() if b["taken"] > newest]


def ask_host(instance, action, **config):
    """Run this file on the host with SSM and return its answer."""
    code = base64.b64encode(gzip.compress(Path(__file__).read_bytes())).decode()
    data = base64.b64encode(json.dumps({"action": action, **config}).encode()).decode()
    script = ["set -eu", "umask 077", "d=$(mktemp -d)", "trap 'rm -rf \"$d\"' EXIT",
              f"echo {code} | base64 -d | gunzip > \"$d/restore-e5.py\"",
              f"echo {data} | base64 -d | python3 \"$d/restore-e5.py\" --host"]
    sent = json.loads(aws("ssm", "send-command", "--cli-input-json", json.dumps({
        "DocumentName": "AWS-RunShellScript", "InstanceIds": [instance],
        "Comment": f"E5 {action}", "TimeoutSeconds": 60,
        "Parameters": {"commands": script, "executionTimeout": [str(HOST_TIMEOUT)]}})))
    command = sent["Command"]["CommandId"]
    deadline, errors = time.time() + HOST_TIMEOUT + 90, 0
    while time.time() < deadline:
        time.sleep(1)
        try:
            state = json.loads(aws("ssm", "get-command-invocation", "--command-id", command,
                                   "--instance-id", instance))
        except RuntimeError as error:
            # Not registered yet, or a short network problem: the host carries on.
            problem, errors = str(error), errors + 1
            if errors == 20 or "AccessDenied" in problem:
                break
            continue
        errors = 0
        if state["Status"] in ("Pending", "InProgress", "Delayed"):
            continue
        for line in state["StandardOutputContent"].splitlines():
            if line.startswith(RESULT_MARK):
                return json.loads(line[len(RESULT_MARK):])
        problem = f"{state['Status']} {state['StandardErrorContent'][-500:]}"
        break
    else:
        problem = "等待逾時"
    raise RuntimeError(f"沒有收到主機的結果（{action}）：{problem}\n"
                       f"主機可能仍在執行，請到 Systems Manager 的 Run Command 查看 {command}")


def prepare(instance, bucket, backups, dry_run):
    """Let the host verify backups, newest first, until one is good."""
    for backup in backups[:3]:
        print(f"[1/3] 主機下載並檢查 {show_time(backup['taken'])} 的備份…", flush=True)
        url = aws("s3", "presign", f"s3://{bucket}/{backup['key']}",
                  "--expires-in", str(LINK_SECONDS)).strip().strip('"')
        facts = ask_host(instance, "prepare", url=url, dry_run=dry_run,
                         **{k: backup[k] for k in ("stamp", "size", "version")})
        if "fatal" not in facts:
            return backup, facts
        print(f"[警告] 這份不能用：{facts['fatal']}")
    raise RuntimeError("試過的備份都不能用，遊戲沒有停止，世界沒有改變")


def confirm(question):
    return input(f"\n{question}\n確認請輸入 yes，其他輸入會取消：").strip() == "yes"


def finish(instance, result, title, rows):
    """Report the result of a swap; return the exit code."""
    if "fatal" in result:
        raise RuntimeError(f"沒有停止遊戲，世界沒有改變：{result['fatal']}")
    if result["outcome"] == "failed":
        print(f"\n[ERROR] {title}失敗，自動退回也失敗。遊戲可能是停止的，請立即人工處理")
        print(f"原因：{result['error']}\n退回時：{result['undo_error']}")
        print(f"原本的世界若不在 {WORLD}，就在主機的 {WORK / result['kept'] / 'world'}")
        return 2
    down = result["ready"] - result["stopping"] if "stopping" in result else 0
    good = result["outcome"] == "restored"
    if good:
        print(f"\n[OK] {show_time(result['ready'])} 玩家可以連線了，請 R1 發恢復公告")
        print("[3/3] 為現在的世界做一份新備份…", flush=True)
        try:
            backup = ask_host(instance, "backup")
            fresh = backup.get("fatal") or f"成功，{show_time(backup['finished'])}"
        except RuntimeError as error:
            fresh = f"未確認：{error}"
    else:
        print(f"\n[ERROR] {title}失敗，已自動退回原本的世界：{result['error']}")
        fresh = "未執行"
    rows += [
        ("結果", "成功" if good else f"失敗，已自動退回（{result['error']}）"),
        ("開始停服", show_time(result["stopping"]) if "stopping" in result else "未停服"),
        ("恢復連線", show_time(result["ready"])),
        ("服務中斷", show_length(down)),
        ("連線檢查", "伺服器有回應；玩家登入與建築：待人工確認"),
        ("新備份", fresh),
        ("自動備份排程", "執行中" if result["timer"] else "**沒有在執行，請檢查**")]
    print(f"\n--- 可貼到 Issue 的紀錄（不含桶名、主機 ID 與帳號 ID）---\n\n### {title}\n")
    print("| 項目 | 內容（台灣時間） |\n|---|---|")
    for name, value in rows:
        print(f"| {name} | {' '.join(str(value).split()).replace('|', '/')} |")
    if good:
        print(f"\n原本的世界保存在主機的 {WORK / result['kept']}。"
              "要退回請執行 --rollback，確認不需要後再刪除")
    return 0 if good else 1


def restore(args):
    begun = time.time()
    bucket = args.bucket or find_bucket()
    instance = args.instance or find_instance()
    backups, hidden = find_backups(bucket, args.before)
    if hidden:
        print(f"[警告] 有 {len(hidden)} 份更接近事故的備份被刪除或覆寫。"
              "被刪除的可以先取消，用 restore-e4.py 救回後再執行")
    if not backups:
        raise RuntimeError("事故前沒有可用的備份，沒有做任何變更")
    backup, facts = prepare(instance, bucket, backups, args.dry_run)

    lost = args.before - backup["taken"]
    print("\n[OK] 備份完整，準備還原：")
    print(f"  世界會回到：{show_time(backup['taken'])}（事故前 {show_length(lost)}）")
    print(f"  內容：地圖 {facts['blocks']:,} 個區塊，{facts.get('players', '?')} 位玩家，"
          f"{len(facts['databases'])} 個資料庫檢查通過")
    if facts["missing"]:
        print(f"  [警告] 備份沒有這些檔案：{'、'.join(facts['missing'])}")
    if lost > 600:
        print("  [警告] 備份比事故早超過 10 分鐘，請確認自動備份是否正常")
    if not facts["running"]:
        print("  [警告] 遊戲容器目前是停止的，還原後會啟動")
    if args.dry_run:
        print(f"\n[OK] 演練結束，用時 {show_length(time.time() - begun)}。"
              "遊戲沒有停止，世界沒有改變")
        return 0
    try:
        agreed = confirm("這個時間之後的建築、物品、密碼與封鎖名單都會消失，遊戲會中斷。")
    except (KeyboardInterrupt, EOFError):
        agreed = False
    if not agreed:
        ask_host(instance, "discard")
        print("\n已取消。遊戲沒有停止，世界沒有改變")
        return 1

    print("[2/3] 停服、換上備份、重新開服…（請不要關閉視窗）", flush=True)
    result = ask_host(instance, "apply", stamp=backup["stamp"])
    return finish(instance, result, "E5 世界還原", [
        ("事故開始", show_time(args.before)),
        ("執行腳本", show_time(begun)),
        ("還原到幾點的版本", show_time(backup["taken"])),
        ("事故前遺失的進度", show_length(lost)),
        ("備份檢查", f"{len(facts['databases'])} 個資料庫通過，地圖 {facts['blocks']:,} 個區塊")])


def rollback(args):
    begun = time.time()
    instance = args.instance or find_instance()
    print("[1/3] 查看主機保存的世界…", flush=True)
    kept = ask_host(instance, "find_kept")
    if "fatal" in kept:
        raise RuntimeError(kept["fatal"])
    print(f"會換回 {kept['name']}，它最後的變更時間是 {show_time(kept['last_change'])}")
    print("現在的世界也會保存，再執行一次 --rollback 就能換回來")
    if args.dry_run:
        return 0
    if not confirm("遊戲會中斷。"):
        print("已取消，沒有做任何變更")
        return 1
    print("[2/3] 停服、換回世界、重新開服…（請不要關閉視窗）", flush=True)
    return finish(instance, ask_host(instance, "rollback", name=kept["name"]),
                  "E5 退回還原前的世界",
                  [("執行腳本", show_time(begun)),
                   ("換回的世界最後變更", show_time(kept["last_change"]))])


def main():
    if sys.argv[1:] == ["--host"]:
        return host_main()
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--before", type=parse_before, metavar="TIME")
    what.add_argument("--rollback", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--bucket", help="default: found automatically")
    parser.add_argument("--instance", help=f"default: the running {INSTANCE_NAME}")
    args = parser.parse_args()
    if not args.dry_run and not sys.stdin.isatty():
        raise RuntimeError("需要由人在終端機確認，不能用管線或排程執行")
    return rollback(args) if args.rollback else restore(args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as error:
        sys.exit(f"[ERROR] {error}")
    except (KeyboardInterrupt, EOFError):
        sys.exit("\n[ERROR] 已中斷。若已輸入 yes，主機仍會做完，"
                 "請到 Systems Manager 的 Run Command 查看結果")
