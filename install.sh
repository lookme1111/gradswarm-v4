#!/usr/bin/env bash
# gradswarm 一键安装（Linux / macOS），可重复执行。
# 作用：准备 Python 虚拟环境并装齐运行所需依赖；检测可选 EDA 工具与前端环境。
set -euo pipefail

# 切到脚本所在的仓库根目录
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

echo "==> [1/4] 检查 Python（需要 3.10 及以上）"
PY_BIN=""
for cand in python3 python; do
  if command -v "$cand" >/dev/null 2>&1; then
    if "$cand" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)'; then
      PY_BIN="$cand"; break
    fi
  fi
done
if [ -z "$PY_BIN" ]; then
  echo "未找到 Python 3.10+。请先安装："
  echo "  Ubuntu/Debian: sudo apt-get update && sudo apt-get install -y python3 python3-venv python3-pip"
  echo "  macOS: brew install python"
  exit 1
fi
echo "使用 $PY_BIN：$("$PY_BIN" --version)"

echo "==> [2/4] 创建虚拟环境 .venv"
if [ ! -d ".venv" ]; then "$PY_BIN" -m venv .venv; fi
# 升级 pip（失败不致命，保留国内环境兼容）
.venv/bin/python -m pip install --upgrade pip >/dev/null 2>&1 || true

echo "==> [3/4] 安装 Python 依赖"
.venv/bin/python -m pip install -r requirements.txt

echo "==> [4/4] 检测可选组件（不影响离线运行）"
miss=()
for tool in iverilog vvp yosys abc; do
  if ! command -v "$tool" >/dev/null 2>&1; then miss+=("$tool"); fi
done
if [ "${#miss[@]}" -gt 0 ]; then
  echo "未检测到：${miss[*]}"
  echo "  不装也能跑：平台在缺失时自动走确定性离线模拟并明确标注。"
  echo "  需要真实仿真/综合时可安装："
  echo "    Ubuntu/Debian: sudo apt-get install -y iverilog yosys"
  echo "    macOS: brew install icarus-verilog yosys"
else
  echo "EDA 工具齐全：iverilog/vvp/yosys/abc"
fi

# 前端：dist 已随仓库提供；仅当缺失且有 Node 时才构建
if [ ! -f "frontend/dist/index.html" ]; then
  if command -v npm >/dev/null 2>&1; then
    echo "前端产物缺失，使用 Node 构建…"
    (cd frontend && npm install && npm run build)
  else
    echo "未检测到 npm 且 frontend/dist 缺失：界面无法启动；命令行仍可正常使用。"
  fi
else
  echo "前端产物已就绪，无需 Node。"
fi

echo ""
echo "✅ 安装完成。下一步："
echo "  启动图形界面： ./run.sh"
echo "  命令行自检：   .venv/bin/python -m gradswarm doctor"
