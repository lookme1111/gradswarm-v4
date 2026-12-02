#!/usr/bin/env bash
# gradswarm 一键启动图形界面（Linux / macOS）。
# 未安装时自动先执行 install.sh；参数透传给 server.py（如 --port 9000 --host 0.0.0.0）。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [ ! -d ".venv" ]; then
  echo "首次运行，先执行安装…"
  bash "$ROOT/install.sh"
fi

PORT="${PORT:-8765}"
HOST="${HOST:-127.0.0.1}"
echo "启动图形界面：http://$HOST:$PORT （Ctrl+C 停止）"
exec .venv/bin/python webapp/server.py --host "$HOST" --port "$PORT" "$@"
