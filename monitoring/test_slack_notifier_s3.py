"""Offline regression tests for the CloudFormation inline Lambda; no AWS/Slack calls."""
import json
import os
from pathlib import Path
import sys
import textwrap
import types
import unittest
from unittest.mock import Mock, patch

template = Path(__file__).with_name("slack-notifier.yaml").read_text(encoding="utf-8")
code = template.split("ZipFile: |\n", 1)[1].split("\n  AllowSnsInvoke:", 1)[0]
module = types.ModuleType("notifier")
exec(compile(textwrap.dedent(code), "slack-notifier-inline.py", "exec"), module.__dict__)
BUCKET = "synthetic-r4-backups"
REGION = "ap-southeast-2"
TS = "2026-12-29T07:00:00Z"
SKIP = {"luanti-server-heartbeat", "luanti-memory-high"}


def sns(value):
    return {"Subject": "Synthetic test", "Message": json.dumps(value), "Timestamp": TS}


def record(kind="ObjectRemoved:DeleteMarkerCreated", bucket=BUCKET, region=REGION, key="backups%2FSECRET_BACKUP_KEY"):
    return {
        "eventSource": "aws:s3", "awsRegion": region, "eventTime": TS,
        "eventName": kind, "userIdentity": {"principalId": "SECRET_IDENTITY"},
        "requestParameters": {"sourceIPAddress": "192.0.2.45"},
        "s3": {"bucket": {"name": bucket}, "object": {"key": key}},
    }


def alarm(name="luanti-disk-high", state="ALARM"):
    return sns({"AlarmName": name, "NewStateValue": state, "OldStateValue": "OK",
                "StateChangeTime": TS, "NewStateReason": "synthetic"})


class OfflineTest(unittest.TestCase):
    def fmt(self, value, bucket=BUCKET, region=REGION):
        return module.format_sns_record(sns(value), bucket, region)

    def test_delete_redacts_raw_fields(self):
        result = self.fmt({"Records": [record()]})
        self.assertIn("2026-12-29 15:00:00", result)
        for secret in ["SECRET_BACKUP_KEY", "SECRET_IDENTITY", "192.0.2.45", BUCKET]:
            self.assertNotIn(secret, result)

    def test_only_delete_marker(self):
        for kind in ("ObjectRemoved:Delete", "LifecycleExpiration:Delete",
                     "LifecycleExpiration:DeleteMarkerCreated", "ObjectCreated:Put"):
            self.assertIsNone(self.fmt({"Records": [record(kind)]}))
        self.assertIsNotNone(self.fmt({"Records": [record()]}))

    def test_backup_prefix_only(self):
        for key in ("other/backup", "backups-other/file", "BACKUPS/file", None,
                    "backups%252Ffile"):
            self.assertIsNone(self.fmt({"Records": [record(key=key)]}))
        for key in ("backups/file", "backups%2Ffile", "backups%2Ffile+name"):
            self.assertIsNotNone(self.fmt({"Records": [record(key=key)]}))

    def test_testevent_separate(self):
        result = self.fmt({"Service": "Amazon S3", "Event": "s3:TestEvent",
                          "Time": TS, "Bucket": BUCKET})
        self.assertIsNotNone(result)
        self.assertNotIn(BUCKET, result)
        self.assertNotEqual(result, self.fmt({"Records": [record()]}))

    def test_wrong_bucket_or_region(self):
        self.assertIsNone(self.fmt({"Records": [record(bucket="other-bucket")]}))
        self.assertIsNone(self.fmt({"Records": [record(region="us-east-1")]}))
        self.assertIsNone(self.fmt({"Records": [record()]}, bucket=""))

    def test_malformed_nondelete_and_unknown_json(self):
        for value in [{"Records": "bad"}, {"Records": [None, record("ObjectCreated:Put")]},
                      {"unknown": "SECRET"}, {"Service": "Amazon S3", "Bucket": "SECRET"}]:
            self.assertIsNone(self.fmt(value))

    def test_mixed_records(self):
        result = self.fmt({"Records": [record(), record(bucket="other-bucket"), None]})
        self.assertIsNotNone(result)
        self.assertNotIn("other-bucket", result)

    def test_cloudwatch_and_skip(self):
        for name in SKIP:
            self.assertTrue(module.should_skip(alarm(name), SKIP))
        for state in ("OK", "ALARM", "INSUFFICIENT_DATA"):
            self.assertIn(state, module.format_sns_record(alarm(state=state)))
        self.assertFalse(module.should_skip(alarm(), SKIP))

    def test_plain_r3(self):
        value = {"Subject": "R3", "Message": "[R3 auto-check] OK", "Timestamp": TS}
        self.assertIn("[R3 auto-check] OK", module.format_sns_record(value))

    def test_bad_time_not_forwarded(self):
        value = record()
        value["eventTime"] = "SECRET_TIME"
        self.assertNotIn("SECRET_TIME", self.fmt({"Records": [value]}))

    def test_handler_no_network(self):
        ssm = Mock()
        ssm.get_parameter.return_value = {"Parameter": {"Value": "FAKE_WEBHOOK"}}
        fake_boto3 = types.SimpleNamespace(client=Mock(return_value=ssm))
        event = {"Records": [{"Sns": x} for x in [
            alarm("luanti-server-heartbeat"), alarm("luanti-memory-high"),
            alarm(), sns({"Records": [record()]}),
            sns({"Records": [record(bucket="other-bucket")]})]]}
        env = {"WEBHOOK_PARAM": "/luanti/r5/slack", "SKIP_ALARMS": ",".join(SKIP),
               "BACKUP_BUCKET_NAME": BUCKET, "EXPECTED_REGION": REGION}
        with patch.dict(sys.modules, {"boto3": fake_boto3}), patch.dict(os.environ, env), \
             patch.object(module, "post_slack") as post:
            self.assertEqual(module.handler(event, None), {"sent": 2, "skipped": 3})
            self.assertEqual(post.call_count, 2)
            ssm.get_parameter.assert_called_once_with(Name="/luanti/r5/slack", WithDecryption=True)


if __name__ == "__main__":
    unittest.main()
