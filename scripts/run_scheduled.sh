#!/usr/bin/env bash
# One scheduled Market Intelligence run on the Linux/Jupyter server, for cron (docs/BAN_GIAO.md, section 6):
# pipeline -> auto review -> UI export -> GitLab Pages push. Never prints the API key.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${MI_PYTHON:-$ROOT/.venv/bin/python}"
KEY_FILE="${MI_KEY_FILE:-$HOME/.mi_gateway_key}"
LOG="$ROOT/var/live/logs/scheduled.log"
mkdir -p "$ROOT/var/live/logs"
cd "$ROOT"

# Outbound web and AI gateway go through the company proxy; internal hosts (GitLab over SSH) do not.
PROXY="${MI_PROXY:-http://proxy-pdc.vn.prod:3128}"
export HTTPS_PROXY="$PROXY" HTTP_PROXY="$PROXY" https_proxy="$PROXY" http_proxy="$PROXY"
export NO_PROXY="localhost,127.0.0.1,git.homecredit.net,.vn.prod" no_proxy="localhost,127.0.0.1,git.homecredit.net,.vn.prod"
export PYTHONIOENCODING=utf-8

stamp() { date '+%Y-%m-%d %H:%M:%S'; }
if [ ! -r "$KEY_FILE" ]; then
    echo "$(stamp) SKIP no API key file at $KEY_FILE (create it with chmod 600)" >> "$LOG"
    exit 2
fi
OPENAI_API_KEY="$(tr -d '\r\n' < "$KEY_FILE")"
export OPENAI_API_KEY

echo "$(stamp) START scheduled run" >> "$LOG"
# flock: never two runs at once (the pipeline also holds its own lock, which expires after 12 hours).
flock -n -E 75 "/tmp/mi-run-$(id -u).lock" "$PY" -u app/server.py --once >> "$LOG" 2>&1
rc=$?
[ "$rc" -eq 75 ] && echo "$(stamp) SKIP another run is still going" >> "$LOG"
echo "$(stamp) END rc=$rc" >> "$LOG"
exit "$rc"
