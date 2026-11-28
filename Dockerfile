# syntax=docker/dockerfile:1

# ============================================================================
# gradswarm —— 双轨毕业设计 + 论文 Swarm 平台
# 多阶段构建：Stage 1 编译 React 前端，Stage 2 装 Python 运行时与系统依赖。
# ============================================================================

# ---------- Stage 1: 构建 React 前端（产出 frontend/dist） ----------
FROM node:20-alpine AS frontend-build
WORKDIR /build

# 先拷贝依赖清单，利用 Docker 层缓存
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

# 拷贝前端源码并构建
COPY frontend/ ./
RUN npm run build

# ---------- Stage 2: Python 运行时 + 系统依赖 ----------
FROM python:3.12-slim
WORKDIR /app

# 系统依赖：
#   - iverilog         IC 方向：Verilog 编译（iverilog）+ 仿真（vvp）
#   - chromium         web 方向：无头浏览器真实页面截图
#   - fonts-noto-cjk   matplotlib 图表中文渲染（避免豆腐块）
RUN apt-get update && apt-get install -y --no-install-recommends \
        iverilog \
        chromium \
        fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

# Python 依赖
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 后端源码 + 配置 + 论文模板
COPY gradswarm/ ./gradswarm/
COPY config/ ./config/
COPY webapp/ ./webapp/
COPY templates/ ./templates/
COPY pyproject.toml ./

# 前端构建产物（来自 Stage 1）
COPY --from=frontend-build /build/dist ./frontend/dist

# 运行成果持久化目录（docker-compose 会挂载宿主机 ./runs 到这里）
RUN mkdir -p /app/runs

# 容器内默认用 subprocess 沙箱：容器本身就是隔离边界，避免 docker-in-docker
ENV GRADSWARM_SANDBOX=subprocess \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    PORT=8765

EXPOSE 8765

# 监听 0.0.0.0 以便宿主机端口映射访问
CMD ["python", "webapp/server.py", "--host", "0.0.0.0", "--port", "8765"]
