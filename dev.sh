#!/usr/bin/env bash
# AINews 一键本地开发：先起 API（8001），再起 Vite（5174）。Ctrl+C 会结束两者。
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

cd "$ROOT/backend"
if [[ ! -d .venv ]]; then
  echo "[AINews] 创建 Python 虚拟环境…"
  python3 -m venv .venv
fi
if [[ ! -f .venv/bin/uvicorn ]]; then
  echo "[AINews] 安装后端依赖…"
  .venv/bin/pip install -q -r requirements.txt
fi

cleanup() {
  if [[ -n "${UV_PID:-}" ]] && kill -0 "$UV_PID" 2>/dev/null; then
    echo ""
    echo "[AINews] 停止 API (pid $UV_PID)"
    kill "$UV_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

echo "[AINews] 启动 API → http://127.0.0.1:8001 （与 Goros 8000 错开）"
.venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8001 &
UV_PID=$!

cd "$ROOT/frontend"
if [[ ! -d node_modules ]]; then
  echo "[AINews] 安装前端依赖…"
  npm install
fi

echo "[AINews] 启动前端 → http://localhost:5174"
npm run dev
