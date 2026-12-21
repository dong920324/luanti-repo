#!/bin/bash
# 24in
# Read-only host checks. No AWS credentials or network access are required.
set -euo pipefail

name=luanti-server
data=/opt/luanti/data
world="$data/.minetest/worlds/world"
inspect() { docker container inspect --format "$1" "$name"; }
fail() { echo "FAIL: $*" >&2; exit 1; }

systemctl is-enabled --quiet docker || fail 'Docker is not enabled at boot.'
systemctl is-active --quiet docker || fail 'Docker is not running.'
state=$(inspect '{{.State.Status}}') || fail "Cannot inspect $name."
[[ "$state" == running ]] || fail "Container state: $state"
policy=$(inspect '{{.HostConfig.RestartPolicy.Name}}')
[[ "$policy" == unless-stopped || "$policy" == always ]] || fail "Restart policy: $policy"
image=$(inspect '{{.Config.Image}}')
echo "Image: $image | Restart: $policy"
if [[ "$image" != ghcr.io/luanti-org/luanti:5.18.1 ]]; then
  echo 'NOTE: Check the running engine version separately. Do not pull a replacement.'
fi
ports=$(inspect '{{range (index .NetworkSettings.Ports "30000/udp")}}{{println .HostPort}}{{end}}')
grep -Fxq '30000' <<< "$ports" || fail 'Missing UDP port 30000 on the host.'
mount=$(inspect '{{range .Mounts}}{{if eq .Destination "/var/lib/minetest"}}{{.Source}} {{.RW}}{{end}}{{end}}')
[[ "$mount" == "$data true" ]] || fail 'Check the writable data mount.'
[[ -s "$world/world.mt" ]] || fail 'Missing world.mt. Check the mounted disk before starting a new world.'
grep -Eq '^[[:space:]]*gameid[[:space:]]*=[[:space:]]*minetest[[:space:]]*$' "$world/world.mt" ||
  fail 'Unexpected game ID in world.mt.'
findmnt -T "$world" -o TARGET,SOURCE,FSTYPE
echo 'PASS: host checks only. Verify EBS, Elastic IP, tags and client access separately.'
