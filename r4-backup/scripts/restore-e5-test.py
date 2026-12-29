#!/usr/bin/env python3
"""Local simulation of restore-e5.py. Touches no AWS account and no Docker.

  python3 restore-e5-test.py [-v]        (Linux; under a minute)

aws, docker and systemctl are replaced by small fakes in a temporary folder.
Real parts: restore-e5.py itself, the payload it sends to the host, the real
backup script (../config/luanti-r4-world-backup.sh, or $BACKUP_SCRIPT), tar,
SQLite, and a UDP server that answers like Luanti only if the world is usable.
"""
import concurrent.futures
import contextlib
import hashlib
import http.server
import io
import json
import os
import pty
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "restore-e5.py"
BACKUP = Path(os.environ.get("BACKUP_SCRIPT",
                             HERE.parent / "config" / "luanti-r4-world-backup.sh"))
TAIPEI = timezone(timedelta(hours=8))
HOUSE, RUINS = b"house", b"air"

FAKE_AWS = r'''
import base64, gzip, json, os, re, shutil, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path
root = Path(os.environ["E5_TEST"]); a = sys.argv[1:]
store = root / "s3.json"
def objects(): return json.loads(store.read_text())
if a[:2] == ["cloudformation", "describe-stacks"]:
    print(json.dumps({"Stacks": [{"Outputs": [
        {"OutputKey": "BackupBucketName", "OutputValue": "test-bucket"}]}]}))
elif a[:2] == ["ec2", "describe-instances"]:
    print('["i-test"]')
elif a[:2] == ["sts", "get-caller-identity"]:
    print("arn:aws:sts::000000000000:assumed-role/luanti-ec2-role/i-test")
elif a[:2] == ["s3api", "list-object-versions"]:
    print(json.dumps({"Versions": objects()}))
elif a[:2] == ["s3", "presign"]:
    print(f"http://127.0.0.1:{os.environ['E5_HTTP']}/" + a[2].split("/", 3)[3])
elif a[:2] == ["s3", "cp"]:
    key = a[3].split("/", 3)[3]
    shutil.copy(a[2], root / "s3" / Path(key).name)
    now = datetime.now(timezone.utc).isoformat()
    store.write_text(json.dumps(objects() + [{"Key": key, "VersionId": "v-" + key,
        "IsLatest": True, "LastModified": now, "Size": os.path.getsize(a[2])}]))
elif a[:2] == ["ssm", "send-command"]:
    request = json.loads(a[a.index("--cli-input-json") + 1])
    assert len(json.dumps(request)) < 60000, "too large for SSM"
    text = "\n".join(request["Parameters"]["commands"])
    # Point the payload at the test folder; everything else runs unchanged.
    code = re.search(r"echo (\S+) \| base64 -d \| gunzip", text)[1]
    source = gzip.decompress(base64.b64decode(code)).decode()
    source = source.replace("/opt/luanti/", f"{root}/")
    source = source.replace("GAME_PORT = 30000", f"GAME_PORT = {os.environ['E5_PORT']}")
    source = source.replace("HEALTH_SECONDS = 90", "HEALTH_SECONDS = 4")
    text = text.replace(code, base64.b64encode(gzip.compress(source.encode())).decode())
    with open(root / "commands.log", "a") as log: log.write(request["Comment"] + "\n")
    done = subprocess.run(["sh", "-c", text], capture_output=True, text=True)
    (root / "answer.json").write_text(json.dumps({
        "Status": "Success" if done.returncode == 0 else "Failed",
        "StandardOutputContent": done.stdout, "StandardErrorContent": done.stderr}))
    (root / "not-ready").touch()
    print(json.dumps({"Command": {"CommandId": "c-1"}}))
elif a[:2] == ["ssm", "get-command-invocation"]:
    if (root / "not-ready").exists():
        (root / "not-ready").unlink()
        sys.exit("InvocationDoesNotExist")
    print((root / "answer.json").read_text())
else:
    sys.exit(f"fake aws: unexpected {a}")
'''

FAKE_DOCKER = r'''
import json, os, signal, subprocess, sys, time
from pathlib import Path
root = Path(os.environ["E5_TEST"]); a = sys.argv[1:]
pid, started = root / "game.pid", root / "game.started"
with open(root / "docker.log", "a") as log: log.write(a[0] + "\n")
def running():
    try: os.kill(int(pid.read_text()), 0); return True
    except (OSError, ValueError): return False
if a[0] == "inspect" and "Mounts" in a[2]:
    print(json.dumps([{"Source": str(root / "data")}]))
elif a[0] == "inspect":
    print(json.dumps({"Running": running(), "StartedAt": started.read_text()}))
elif a[0] == "start" and not running():
    game = subprocess.Popen([sys.executable, str(root / "game.py")], start_new_session=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pid.write_text(str(game.pid)); started.write_text(str(time.time()))
elif a[0] == "stop":
    if (root / "slow-stop").exists():
        (root / "stopping").touch(); time.sleep(2)
    if running(): os.kill(int(pid.read_text()), signal.SIGTERM)
    pid.write_text("")
'''

GAME = r'''
import os, socket, sqlite3, sys
world = os.environ["E5_TEST"] + "/data/.minetest/worlds/world"
if os.path.exists(world + "/crash.txt"): sys.exit(1)
sqlite3.connect(world + "/map.sqlite").execute("select count(*) from blocks").fetchone()
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", int(os.environ["E5_PORT"])))
while True:
    data, who = s.recvfrom(1024)
    if data == b"\x4f\x45\x74\x03\x00\x00\x00\x01":
        s.sendto(b"\x4f\x45\x74\x03\x00\x01\x00\x03\xff\xdc\x00\x01\x00\x02", who)
'''

FAKE_SYSTEMCTL = r'''
import os, subprocess, sys
from pathlib import Path
root = Path(os.environ["E5_TEST"]); action, unit = sys.argv[1], sys.argv[-1]
timer = root / "timer-active"
if unit.endswith(".service"):
    if action == "start": sys.exit(subprocess.run(["bash", str(root / "backup.sh")]).returncode)
elif action == "is-active": sys.exit(0 if timer.exists() else 3)
elif action == "start": timer.touch()
elif action == "stop": timer.unlink()
'''


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Restore(unittest.TestCase):
    def setUp(self):
        self.root = root = Path(tempfile.mkdtemp(prefix="e5-test-"))
        self.world = root / "data/.minetest/worlds/world"
        self.world.mkdir(parents=True)
        (root / "s3").mkdir()
        (root / "bin").mkdir()
        (root / "tmp").mkdir()
        (root / "s3.json").write_text("[]")
        (root / "game.pid").write_text("")
        (root / "game.py").write_text(GAME)
        (root / "timer-active").touch()
        for name, code in (("aws", FAKE_AWS), ("docker", FAKE_DOCKER),
                           ("systemctl", FAKE_SYSTEMCTL)):
            path = root / "bin" / name
            path.write_text(f"#!{sys.executable}\n{code}")
            path.chmod(0o755)
        (root / "backup.sh").write_text(BACKUP.read_text()
            .replace("/opt/luanti/", f"{root}/").replace("<BACKUP_BUCKET>", "test-bucket"))

        folder = root / "s3"

        class Files(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                key = self.path.lstrip("/")
                body = (folder / Path(key).name).read_bytes()
                self.send_response(200)
                self.send_header("x-amz-version-id", "v-" + key)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Files)
        threading.Thread(target=self.web.serve_forever, daemon=True).start()
        self.env = {**os.environ, "E5_TEST": str(root), "E5_PORT": str(free_port()),
                    "E5_HTTP": str(self.web.server_port), "TMPDIR": str(root / "tmp"),
                    "PATH": f"{root / 'bin'}:{os.environ['PATH']}"}

        # 20 min ago: house. 10 min ago: still a house. Then the damage.
        self.build(HOUSE, players=2)
        self.old = self.backup(minutes_ago=20)
        self.put("env_meta.txt", b"second backup")
        self.good = self.backup(minutes_ago=10)
        self.build(RUINS, players=3)
        self.incident = datetime.now(TAIPEI) - timedelta(minutes=8)
        self.after = self.backup(minutes_ago=5)
        self.fake("docker", "start", "luanti-server")
        (root / "docker.log").write_text("")
        self.before = self.fingerprint()

    def tearDown(self):
        self.fake("docker", "stop", "luanti-server")
        self.web.shutdown()
        self.web.server_close()
        shutil.rmtree(self.root)

    # ---------- helpers ----------
    def fake(self, *command):
        subprocess.run([str(self.root / "bin" / command[0]), *command[1:]],
                       env=self.env, check=True, capture_output=True)

    def put(self, name, data):
        (self.world / name).write_bytes(data)
        (self.world / name).chmod(0o644)

    def build(self, block, players):
        for name in ("map", "players", "auth", "mod_storage"):
            (self.world / f"{name}.sqlite").unlink(missing_ok=True)
            with contextlib.closing(sqlite3.connect(self.world / f"{name}.sqlite")) as db:
                db.execute("create table blocks (pos int, data blob)")
                db.executemany("insert into blocks values (?, ?)",
                               [(n, block * 500) for n in range(200)])
                db.execute("create table player (name text)")
                db.executemany("insert into player values (?)",
                               [(f"p{n}",) for n in range(players)])
                db.commit()
        self.put("world.mt", b"gameid = minetest\nbackend = sqlite3\n")

    def objects(self):
        return json.loads((self.root / "s3.json").read_text())

    def backup(self, minutes_ago):
        """Run the real backup script, then move the result back in time."""
        subprocess.run(["bash", str(self.root / "backup.sh")], env=self.env, check=True,
                       capture_output=True)
        moment = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
        items = self.objects()
        item = items[-1]
        name = f"luanti-world-{moment:%Y%m%dT%H%M%SZ}.tar.gz"
        (self.root / "s3" / Path(item["Key"]).name).rename(self.root / "s3" / name)
        item.update(Key=f"backups/{name}", VersionId=f"v-backups/{name}",
                    LastModified=(moment + timedelta(seconds=4)).isoformat())
        self.save(items)
        return self.root / "s3" / name

    def save(self, items):
        (self.root / "s3.json").write_text(json.dumps(items))

    def resize(self, path):
        items = self.objects()
        for item in items:
            if item["Key"].endswith(path.name):
                item["Size"] = path.stat().st_size
        self.save(items)

    def start(self, *args, answer=None):
        """Start the script on a terminal, like a person would."""
        main, side = pty.openpty()
        process = subprocess.Popen([sys.executable, str(SCRIPT), *args], env=self.env,
                                   stdin=side, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True)
        os.close(side)
        if answer:
            os.write(main, f"{answer}\n".encode())
        self.addCleanup(os.close, main)
        return process

    def e5(self, *args, answer=None):
        process = self.start(*args, answer=answer)
        output = process.communicate(timeout=60)[0]
        if "-v" in sys.argv:
            print(textwrap.indent(output, "    | "))
        return process.returncode, output

    def restore(self, *more, answer="yes"):
        return self.e5("--before", f"{self.incident:%Y-%m-%d %H:%M:%S}", *more, answer=answer)

    def fingerprint(self):
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.world.iterdir()}

    def block(self):
        with contextlib.closing(sqlite3.connect(self.world / "map.sqlite")) as db:
            return db.execute("select data from blocks").fetchone()[0]

    def game_runs(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(1)
            sock.connect(("127.0.0.1", int(self.env["E5_PORT"])))
            try:
                sock.send(b"\x4f\x45\x74\x03\x00\x00\x00\x01")
                return bool(sock.recv(100))
            except OSError:
                return False

    def assert_untouched(self):
        self.assertEqual(self.fingerprint(), self.before)
        self.assertNotIn("stop", (self.root / "docker.log").read_text())
        self.assertEqual(list((self.root / "restore-e5").glob("*-*")), [])
        self.assertTrue(self.game_runs())
        self.assertTrue((self.root / "timer-active").exists())

    # ---------- tests ----------
    def test_restore_then_rollback_then_redo(self):
        code, output = self.restore()
        self.assertEqual(code, 0, output)
        self.assertEqual(self.block(), HOUSE * 500)
        self.assertEqual((self.world / "env_meta.txt").read_bytes(), b"second backup")
        self.assertEqual((self.world / "map.sqlite").stat().st_mode & 0o777, 0o644)
        self.assertTrue(self.game_runs())
        self.assertTrue((self.root / "timer-active").exists())
        self.assertEqual(len(self.objects()), 4, "a new backup must exist")
        self.assertIn("| 結果 | 成功 |", output)
        self.assertNotIn("test-bucket", output)
        self.assertNotIn("i-test", output)

        code, output = self.e5("--rollback", answer="yes")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.fingerprint(), self.before)
        self.assertTrue(self.game_runs())

        code, output = self.e5("--rollback", answer="yes")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.block(), HOUSE * 500)

    def test_dry_run_changes_nothing(self):
        code, output = self.restore("--dry-run", answer=None)
        self.assertEqual(code, 0, output)
        self.assertIn("備份完整", output)
        self.assert_untouched()

    def test_cancel_changes_nothing(self):
        code, output = self.restore(answer="y")
        self.assertEqual(code, 1, output)
        self.assert_untouched()

    def test_backup_running_when_damage_started_is_skipped(self):
        items = self.objects()
        items[1]["LastModified"] = (self.incident + timedelta(seconds=1)).isoformat()
        self.save(items)
        code, output = self.restore()
        self.assertEqual(code, 0, output)
        self.assertFalse((self.world / "env_meta.txt").exists(), "must use the older backup")

    def test_damaged_backup_falls_back_to_older(self):
        data = bytearray(self.good.read_bytes())
        data[len(data) // 2] ^= 0xFF
        self.good.write_bytes(data)
        code, output = self.restore()
        self.assertEqual(code, 0, output)
        self.assertIn("這份不能用", output)
        self.assertFalse((self.world / "env_meta.txt").exists())

    def test_empty_map_says_what_to_do(self):
        for path in (self.old, self.good):
            shutil.rmtree(self.root / "edit", ignore_errors=True)
            with tarfile.open(path) as tar:
                tar.extractall(self.root / "edit", filter="data")
            with contextlib.closing(sqlite3.connect(self.root / "edit/world/map.sqlite")) as db:
                db.execute("delete from blocks")
                db.commit()
            with tarfile.open(path, "w:gz") as tar:
                tar.add(self.root / "edit/world", "world")
            self.resize(path)
        code, output = self.restore("--dry-run", answer=None)
        self.assertEqual(code, 1, output)
        self.assertIn("先讓一位玩家登入", output)
        self.assert_untouched()

    def test_unsafe_archive_is_refused(self):
        for path in (self.old, self.good):
            with tarfile.open(path, "w:gz") as tar:
                item = tarfile.TarInfo("world/../../../escaped")
                item.size = 1
                tar.addfile(item, io.BytesIO(b"x"))
            self.resize(path)
        code, output = self.restore()
        self.assertEqual(code, 1, output)
        self.assertFalse((self.root / "escaped").exists())
        self.assert_untouched()

    def test_world_that_does_not_start_is_undone(self):
        with tarfile.open(self.good) as tar:
            tar.extractall(self.root / "edit", filter="data")
        (self.root / "edit/world/crash.txt").touch()
        with tarfile.open(self.good, "w:gz") as tar:
            tar.add(self.root / "edit/world", "world")
        self.resize(self.good)
        code, output = self.restore()
        self.assertEqual(code, 1, output)
        self.assertIn("已自動退回", output)
        self.assertEqual(self.fingerprint(), self.before)
        self.assertTrue(self.game_runs())
        self.assertTrue((self.root / "timer-active").exists())

    def test_stop_signal_during_swap_is_undone(self):
        (self.root / "slow-stop").touch()
        process = self.start("--before", f"{self.incident:%Y-%m-%d %H:%M:%S}", answer="yes")
        while not (self.root / "stopping").exists():
            self.assertIsNone(process.poll())
            time.sleep(0.05)
        found = subprocess.run(["pgrep", "-f", f"^python3 {self.root}/tmp/.*restore-e5.py --host"],
                               capture_output=True, text=True).stdout.split()
        self.assertEqual(len(found), 1)
        os.kill(int(found[0]), signal.SIGTERM)
        output = process.communicate(timeout=60)[0]
        self.assertEqual(process.returncode, 1, output)
        self.assertEqual(self.fingerprint(), self.before)
        self.assertTrue(self.game_runs())

    def test_hidden_backup_is_reported(self):
        items = self.objects()
        items[1]["IsLatest"] = False
        self.save(items)
        code, output = self.restore("--dry-run", answer=None)
        self.assertEqual(code, 0, output)
        self.assertIn("restore-e4.py", output)

    def test_no_backup_before_incident(self):
        self.save(self.objects()[2:])
        code, output = self.restore()
        self.assertEqual(code, 1, output)
        self.assertIn("沒有可用的備份", output)

    def test_needs_a_person(self):
        done = subprocess.run([sys.executable, str(SCRIPT), "--before", "00:00"],
                              input="yes\n", env=self.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 1)
        self.assertFalse((self.root / "commands.log").exists())


if __name__ == "__main__":
    if not BACKUP.is_file():
        sys.exit(f"找不到備份腳本 {BACKUP}，請用 BACKUP_SCRIPT 指定")
    if any(not argument.startswith("-") for argument in sys.argv[1:]):
        unittest.main()
    # Each test has its own folder and port, so run them side by side.
    names = unittest.defaultTestLoader.getTestCaseNames(Restore)
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for name, done in zip(names, pool.map(lambda name: subprocess.run(
                [sys.executable, __file__, f"Restore.{name}", *sys.argv[1:]],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True), names)):
            failed += done.returncode != 0
            print(f"[{'FAIL' if done.returncode else 'OK'}] {name}")
            if done.returncode or "-v" in sys.argv:
                print(done.stdout)
    print(f"{len(names) - failed}/{len(names)} 通過")
    sys.exit(failed != 0)
