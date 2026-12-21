#!/usr/bin/env bash
# Read-only check. Run only on the team's authorized EC2 via Session Manager.
set -eu
cat /etc/os-release
uname -m
echo "Mounted filesystems:"
df -hT
echo "Memory:"
free -h
echo "CloudWatch Agent status:"
if [ -x /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl ]; then
  /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a status || true
else
  echo "CloudWatch Agent not installed"
fi
echo "Docker containers (names, image, state only):"
if command -v docker >/dev/null 2>&1; then
  docker ps --format '{{.Names}} {{.Image}} {{.Status}}' || echo "Docker not accessible; ask R2"
fi
