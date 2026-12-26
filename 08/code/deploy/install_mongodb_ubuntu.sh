#!/usr/bin/env bash
# Run with sudo on Ubuntu 24.04 amd64. Uses the official MongoDB 8.0 repository.
set -euo pipefail
. /etc/os-release
[[ "$ID" == ubuntu && "$VERSION_ID" == 24.04 && "$(dpkg --print-architecture)" == amd64 ]] || {
  echo "This script targets Ubuntu 24.04 amd64"; exit 1;
}
grep -qw avx /proc/cpuinfo || { echo "MongoDB requires an AVX-capable CPU"; exit 1; }
apt-get update
apt-get install -y ca-certificates curl gnupg python3-venv python3-pip git
curl -fsSL https://www.mongodb.org/static/pgp/server-8.0.asc |
  gpg --dearmor --yes -o /usr/share/keyrings/mongodb-server-8.0.gpg
echo "deb [arch=amd64 signed-by=/usr/share/keyrings/mongodb-server-8.0.gpg] https://repo.mongodb.org/apt/ubuntu noble/mongodb-org/8.0 multiverse" > /etc/apt/sources.list.d/mongodb-org-8.0.list
apt-get update
apt-get install -y mongodb-org
systemctl enable --now mongod
for attempt in $(seq 1 30); do
  if mongosh --quiet --eval 'db.runCommand({ping:1}).ok' | grep -qx 1; then
    mongod --version | head -1
    exit 0
  fi
  sleep 1
done
journalctl -u mongod -n 30 --no-pager
exit 1
