# -*- coding: utf-8 -*-
"""gradswarm 图形化界面后端服务。

基于 Python 标准库 http.server 实现（零额外依赖），封装 gradswarm 的 CLI
命令为 REST API，并提供实时日志流（SSE）、文件上传/下载、项目状态读取。

运行：python webapp/server.py [--port 8765]
"""
from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
import uuid
import queue
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote

# 仓库根目录 = 本文件的上级上级目录
ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "runs"
# React 前端构建产物目录（frontend/dist）
DIST_DIR = ROOT / "frontend" / "dist"

# 让直接 `python webapp/server.py` 运行时也能 import gradswarm 包
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Python 解释器
PY = sys.executable

# 阶段定义（与 gradswarm.core.orchestrator.STAGES 对齐）
STAGES = ["scope", "survey", "architect", "builder", "runner", "writer", "reviewer", "defender"]

STAGE_LABELS = {
    "scope": "范围界定",
    "survey": "文献调研",
    "architect": "架构设计",
    "builder": "代码生成",
    "runner": "实验运行",
    "writer": "论文撰写",
    "reviewer": "论文审稿",
    "defender": "答辩准备",
}

# 阶段分组
STAGE_GROUP = {
    "scope": "设计轨", "survey": "设计轨", "architect": "设计轨", "builder": "设计轨", "runner": "设计轨",
    "writer": "论文轨", "reviewer": "论文轨", "defender": "论文轨",
}


def json_bytes(obj, status=200):
    """构造 JSON 响应 bytes。"""
    body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    return body, status


class RunTask:
    """一个后台运行的 gradswarm 任务，带日志缓冲。"""
    def __init__(self, task_id: str, cmd: list[str], title: str):
        self.id = task_id
        self.cmd = cmd
        self.title = title
        self.status = "running"  # running | done | error
        self.proc: subprocess.Popen | None = None
        self.returncode: int | None = None
        self.output: list[dict] = []  # [{ts, line}]
        self._lock = threading.Lock()
        self.started_at = time.time()
        self.finished_at: float | None = None
        self.queue: queue.Queue = queue.Queue()

    def append(self, line: str):
        with self._lock:
            self.output.append({"ts": time.time(), "line": line})

    def snapshot(self):
        with self._lock:
            return {
                "id": self.id,
                "title": self.title,
                "status": self.status,
                "returncode": self.returncode,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "output": list(self.output),
            }


TASKS: dict[str, RunTask] = {}
TASKS_LOCK = threading.Lock()


def _run_task(task: RunTask, cwd: Path):
    """在后台线程里运行子进程，把 stdout/stderr 合并进 task.output。"""
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    # 图形界面场景默认用 subprocess 沙箱（docker daemon 常未运行），避免 runner 失败。
    env.setdefault("GRADSWARM_SANDBOX", "subprocess")
    try:
        proc = subprocess.Popen(
            task.cmd,
            cwd=str(cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            bufsize=1,
        )
        task.proc = proc
        for line in proc.stdout:
            line = line.rstrip("\n")
            task.append(line)
            task.queue.put(line)
        proc.wait()
        task.returncode = proc.returncode
        task.status = "done" if proc.returncode == 0 else "error"
    except Exception as exc:  # noqa: BLE001
        task.append(f"[后端异常] {exc}")
        task.status = "error"
        task.returncode = -1
    finally:
        task.finished_at = time.time()
        task.queue.put(None)  # 结束信号


# --------------------------------------------------------------------------- #
# 工具函数
# --------------------------------------------------------------------------- #
def _list_runs() -> list[dict]:
    """列出 runs/ 下所有运行目录及其状态。"""
    result = []
    if not RUNS_DIR.exists():
        return result
    for d in sorted(RUNS_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not d.is_dir():
            continue
        proj_file = d / "project.json"
        info = {"run_id": d.name, "path": str(d), "has_project": proj_file.exists()}
        if proj_file.exists():
            try:
                proj = json.loads(proj_file.read_text(encoding="utf-8"))
                info["title"] = proj.get("topic", {}).get("title", "")
                info["major"] = proj.get("topic", {}).get("major", "")
                info["mode"] = proj.get("run", {}).get("mode", "")
                info["profile"] = proj.get("run", {}).get("profile", "")
                info["stage"] = proj.get("meta", {}).get("stage", "")
                info["stages_done"] = proj.get("meta", {}).get("stages_done", [])
                gates = proj.get("meta", {}).get("gates", {})
                info["gates"] = {k: v.get("status") for k, v in gates.items()}
                # 统计
                design = proj.get("design", {})
                thesis = proj.get("thesis", {})
                info["counts"] = {
                    "metrics": len(design.get("metrics", [])),
                    "experiments": len(design.get("experiments", [])),
                    "runs": len(design.get("runs", [])),
                    "artifacts": len(design.get("artifacts", [])),
                    "chapters": len(thesis.get("chapters", [])),
                    "claims": len(thesis.get("claims", [])),
                    "citations": len(thesis.get("citations", [])),
                }
                # 产物文件
                info["artifacts"] = design.get("artifacts", [])
            except Exception as exc:  # noqa: BLE001
                info["error"] = str(exc)
        info["mtime"] = d.stat().st_mtime
        result.append(info)
    return result


def _get_project(run_id: str) -> dict:
    proj_file = RUNS_DIR / run_id / "project.json"
    if not proj_file.exists():
        raise FileNotFoundError(f"运行 {run_id} 不存在或无 project.json")
    return json.loads(proj_file.read_text(encoding="utf-8"))


def _list_topics() -> list[dict]:
    """列出 config/topics/ 下所有题目。"""
    topics_dir = ROOT / "config" / "topics"
    result = []
    if topics_dir.exists():
        import yaml
        for f in sorted(topics_dir.glob("*.yaml")) + sorted(topics_dir.glob("*.yml")):
            try:
                data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
                result.append({
                    "id": f.stem,
                    "file": f.name,
                    "title": data.get("title", f.stem),
                    "major": data.get("major", ""),
                    "degree": data.get("degree", ""),
                })
            except Exception:  # noqa: BLE001
                result.append({"id": f.stem, "file": f.name, "title": f.stem})
    return result


def _run_gradswarm(args: list[str], run_id: str | None = None) -> RunTask:
    """启动一个 gradswarm 后台任务，返回 RunTask。"""
    task_id = uuid.uuid4().hex[:12]
    cmd = [PY, "-m", "gradswarm"] + args
    task = RunTask(task_id, cmd, title=" ".join(args))
    with TASKS_LOCK:
        TASKS[task_id] = task
    threading.Thread(target=_run_task, args=(task, ROOT), daemon=True).start()
    return task


def _list_files_recursive(d: Path, base: Path) -> list[dict]:
    """递归列出目录下的文件（相对 base 的 posix 路径）。"""
    result = []
    if not d.exists():
        return result
    for p in sorted(d.rglob("*")):
        if p.is_file():
            rel = p.relative_to(base).as_posix()
            result.append({
                "path": rel,
                "size": p.stat().st_size,
                "mtime": p.stat().st_mtime,
            })
    return result


# --------------------------------------------------------------------------- #
# HTTP Handler
# --------------------------------------------------------------------------- #
class Handler(BaseHTTPRequestHandler):
    server_version = "gradswarm-web/1.0"

    def log_message(self, fmt, *args):
        pass  # 静默

    # ----- 响应辅助 -----
    def _send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, data: bytes, content_type: str, status=200, extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:  # noqa: BLE001
            return {}

    def _fill_saved_key(self, nm: str, base_url: str, api_key: str) -> tuple[str, str]:
        """前端不接触明文 key：Key 留空时由后端补上当前档位已保存的 key。

        只在「用户没改端点」或「端点与生效档一致」时补，避免把 A 家的 key 发到 B 家。
        """
        base_url = (base_url or "").strip()
        api_key = (api_key or "").strip()
        if api_key:
            return base_url, api_key
        from gradswarm.core.config import ROOT, load_env, load_models_cfg
        env = load_env(ROOT)
        cfg = load_models_cfg(ROOT)
        prof_name = nm or str(env.get("GRADSWARM_PROFILE", "") or "")
        prof = dict((cfg.get("profiles") or {}).get(prof_name) or {})
        main = dict((prof.get("tiers") or {}).get("main") or {})
        env_base = str(env.get(str(main.get("base_url_env", "")), "") or
                       str(main.get("base_url_default", "") or ""))
        if not base_url or base_url.rstrip("/") == env_base.rstrip("/"):
            return base_url or env_base, str(env.get(str(main.get("api_key_env", "")), ""))
        return base_url, api_key

    def _handle_models_remote(self, qs: dict):
        """GET {base_url}/models 拉模型列表（Cherry Studio 的「获取模型列表」同款）。"""
        from gradswarm.knowledge import models_api

        nm = (qs.get("name", [""])[0] or "").strip()
        base_url, api_key = self._fill_saved_key(
            nm, qs.get("base_url", [""])[0], qs.get("api_key", [""])[0]
        )
        self._send_json(models_api.remote_models(base_url=base_url, api_key=api_key))

    # ----- 路由 -----
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        try:
            # 前端页面
            if path == "/" or path == "/index.html":
                self._serve_static("index.html")
                return
            if path.startswith("/assets/"):
                self._serve_static(path[len("/"):])
                return

            # API
            if path == "/api/doctor":
                task = _run_gradswarm(["doctor"])
                self._send_json({"task_id": task.id})
                return

            if path == "/api/runs":
                self._send_json({"runs": _list_runs()})
                return

            if path == "/api/topics":
                self._send_json({"topics": _list_topics()})
                return

            if path == "/api/domains":
                from gradswarm.core import domains
                self._send_json({"domains": domains.list_domains()})
                return

            if path == "/api/domain":
                domain_id = qs.get("id", [""])[0]
                from gradswarm.core import domains
                self._send_json(domains.load_domain(domain_id))
                return

            if path == "/api/models":
                from gradswarm.knowledge import models_api
                self._send_json(models_api.list_profiles())
                return

            # 技能 / 智能体注册表（界面「设置 · 技能 / 智能体」读写同一份 JSON）
            if path == "/api/skills" or path == "/api/agents":
                from gradswarm.core import registry
                self._send_json(registry.load())
                return

            if path == "/api/models/test":
                name = qs.get("name", [""])[0]
                from gradswarm.knowledge import models_api
                self._send_json(models_api.test_profile(name))
                return

            # 「获取模型列表」：GET {base_url}/models，避免手打模型名
            if path == "/api/models/remote":
                self._handle_models_remote(qs)
                return

            if path == "/api/literature/search":
                query = qs.get("query", [""])[0]
                sources = [s.strip() for s in qs.get("source", ["crossref,arxiv,semantic_scholar"])[0].split(",") if s.strip()]
                try:
                    limit = int(qs.get("limit", ["5"])[0])
                except ValueError:
                    limit = 5
                from gradswarm.knowledge import literature
                self._send_json(literature.search_literature(query, sources=sources, max_results=limit))
                return

            if path == "/api/run":
                run_id = qs.get("id", [""])[0]
                proj = _get_project(run_id)
                self._send_json(proj)
                return

            if path == "/api/run/files":
                run_id = qs.get("id", [""])[0]
                run_dir = RUNS_DIR / run_id
                files = _list_files_recursive(run_dir, run_dir)
                self._send_json({"run_id": run_id, "files": files})
                return

            if path == "/api/file":
                run_id = qs.get("run", [""])[0]
                rel = qs.get("path", [""])[0]
                self._serve_file(run_id, rel, download=qs.get("download") == ["1"])
                return

            if path == "/api/task":
                task_id = qs.get("id", [""])[0]
                task = TASKS.get(task_id)
                if not task:
                    self._send_json({"error": "task not found"}, 404)
                    return
                self._send_json(task.snapshot())
                return

            if path == "/api/task/stream":
                task_id = qs.get("id", [""])[0]
                self._serve_sse(task_id)
                return

            if path == "/api/tasks":
                with TASKS_LOCK:
                    tasks = [t.snapshot() for t in TASKS.values()]
                self._send_json({"tasks": tasks})
                return

            # SPA 兜底：未知路径交给 React 前端路由（如 /models /wizard）
            if (DIST_DIR / "index.html").exists():
                self._serve_static("index.html")
                return
            self._send_json({"error": "not found", "path": path}, 404)
        except FileNotFoundError as exc:
            self._send_json({"error": str(exc)}, 404)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._send_json({"error": str(exc)}, 500)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            # 执行 gradswarm 命令
            if path == "/api/exec":
                body = self._read_body()
                command = body.get("command")
                run_id = body.get("run_id", "")
                mock = body.get("mock", True)
                profile = body.get("profile", "")
                topic = body.get("topic", "")
                seed = body.get("seed", 42)

                # 支持 --mock 的命令（有阶段执行的命令）
                MOCK_SUPPORTED = {"plan", "build", "run", "write", "review", "defend", "all"}
                args = [command]
                if run_id:
                    args += ["--run-dir", str(RUNS_DIR / run_id)]
                if command == "init":
                    args += ["--topic", topic or "config/topics/demo_airq.yaml",
                             "--mode", "mock" if mock else "live"]
                    if profile and not mock:
                        args += ["--profile", profile]
                    if seed is not None:
                        args += ["--seed", str(seed)]
                elif command == "verify":
                    if body.get("offline"):
                        args.append("--offline")
                    if mock:
                        args.append("--mock")
                elif command in MOCK_SUPPORTED:
                    if mock:
                        args.append("--mock")
                    if profile and not mock:
                        args += ["--profile", profile]

                task = _run_gradswarm(args, run_id)
                self._send_json({"task_id": task.id, "command": command, "run_id": run_id})
                return

            # 上传题目文件
            if path == "/api/upload/topic":
                self._handle_upload_topic()
                return

            # 上传数据文件到指定运行目录
            if path == "/api/upload/data":
                self._handle_upload_data()
                return

            # 选题向导：根据方向 + 答案生成题目并初始化项目
            if path == "/api/wizard/generate":
                self._handle_wizard_generate()
                return

            # 未保存参数的即时连通性探测（保存前先测）
            if path == "/api/models/probe":
                from gradswarm.knowledge import models_api
                body = self._read_body()
                base_url, api_key = self._fill_saved_key(
                    (body.get("name") or "").strip(),
                    body.get("base_url") or "",
                    body.get("api_key") or "",
                )
                self._send_json(models_api.probe_profile(
                    base_url=base_url,
                    api_key=api_key,
                    model=(body.get("model") or "").strip(),
                ))
                return

            # 「获取模型列表」：GET {base_url}/models，避免手打模型名
            if path == "/api/models/remote":
                self._handle_models_remote(qs)
                return

            # 模型配置：保存 profile 的 base_url / api_key / model 到 .env
            if path == "/api/models/save":
                body = self._read_body()
                name = (body.get("name") or "").strip()
                if not name:
                    self._send_json({"error": "name 不能为空"}, 400)
                    return
                from gradswarm.knowledge import models_api
                try:
                    snap = models_api.save_profile(
                        name,
                        base_url=(body.get("base_url") or "").strip(),
                        api_key=(body.get("api_key") or "").strip(),
                        model=(body.get("model") or "").strip(),
                    )
                    self._send_json({"ok": True, **snap})
                except Exception as exc:  # noqa: BLE001
                    self._send_json({"error": str(exc)}, 400)
                return

            # 模型配置：设为默认（激活）
            if path == "/api/models/activate":
                body = self._read_body()
                name = (body.get("name") or "").strip()
                if not name:
                    self._send_json({"error": "name 不能为空"}, 400)
                    return
                from gradswarm.knowledge import models_api
                try:
                    snap = models_api.set_default_profile(name)
                    self._send_json({"ok": True, **snap})
                except Exception as exc:  # noqa: BLE001
                    self._send_json({"error": str(exc)}, 400)
                return

            # 技能：新增 / 更新（id 存在则覆盖）
            if path == "/api/skills/save":
                from gradswarm.core import registry
                try:
                    self._send_json(registry.save_skill(self._read_body()))
                except Exception as exc:  # noqa: BLE001
                    self._send_json({"error": str(exc)}, 400)
                return

            # 智能体：新增 / 更新
            if path == "/api/agents/save":
                from gradswarm.core import registry
                try:
                    self._send_json(registry.save_agent(self._read_body()))
                except Exception as exc:  # noqa: BLE001
                    self._send_json({"error": str(exc)}, 400)
                return

            # 文献检索 + 落库到指定运行
            if path == "/api/literature/save":
                body = self._read_body()
                query = (body.get("query") or "").strip()
                run_id = body.get("run_id", "")
                sources = [s.strip() for s in (body.get("sources") or "crossref,arxiv,semantic_scholar").split(",") if s.strip()]
                limit = int(body.get("limit") or 5)
                if not query:
                    self._send_json({"error": "query 不能为空"}, 400)
                    return
                from gradswarm.knowledge import literature
                out = literature.search_literature(query, sources=sources, max_results=limit)
                saved = 0
                if run_id:
                    proj_path = RUNS_DIR / run_id / "project.json"
                    if proj_path.exists():
                        from gradswarm.core.schema import Citation
                        from gradswarm.core.store import ProjectStore
                        store = ProjectStore.load(RUNS_DIR / run_id)
                        project = store.project
                        existing = {c.id for c in project.thesis.citations}
                        n = len(project.thesis.citations)
                        for c in out["results"]:
                            n += 1
                            cid = f"CT{n}"
                            while cid in existing:
                                n += 1
                                cid = f"CT{n}"
                            existing.add(cid)
                            project.thesis.citations.append(Citation(id=cid, **c))
                            saved += 1
                        store.save()
                self._send_json({"query": query, "results": out["results"],
                                 "errors": out["errors"], "saved": saved})
                return

            self._send_json({"error": "not found", "path": path}, 404)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._send_json({"error": str(exc)}, 500)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        try:
            if path == "/api/run":
                run_id = qs.get("id", [""])[0]
                run_dir = RUNS_DIR / run_id
                if not run_dir.exists():
                    self._send_json({"error": "运行目录不存在"}, 404)
                    return
                shutil.rmtree(run_dir)
                self._send_json({"ok": True, "deleted": run_id})
                return
            if path == "/api/skills/delete":
                from gradswarm.core import registry
                sid = qs.get("id", [""])[0]
                try:
                    self._send_json(registry.delete_skill(sid))
                except Exception as exc:  # noqa: BLE001
                    self._send_json({"error": str(exc)}, 400)
                return
            if path == "/api/agents/delete":
                from gradswarm.core import registry
                aid = qs.get("id", [""])[0]
                try:
                    self._send_json(registry.delete_agent(aid))
                except Exception as exc:  # noqa: BLE001
                    self._send_json({"error": str(exc)}, 400)
                return
            self._send_json({"error": "not found"}, 404)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._send_json({"error": str(exc)}, 500)

    # ----- 具体实现 -----
    def _serve_static(self, name: str):
        # 防止路径穿越
        safe = name.replace("\\", "/")
        if safe.startswith("/") or ".." in safe:
            self._send_json({"error": "invalid path"}, 400)
            return
        # 只从 React 构建产物（frontend/dist）读取静态资源
        f = DIST_DIR / safe
        if not f.exists():
            self._send_json({"error": "not found"}, 404)
            return
        data = f.read_bytes()
        ctype = "text/html; charset=utf-8"
        if f.suffix == ".css":
            ctype = "text/css; charset=utf-8"
        elif f.suffix == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif f.suffix == ".svg":
            ctype = "image/svg+xml"
        elif f.suffix == ".png":
            ctype = "image/png"
        elif f.suffix == ".woff2":
            ctype = "font/woff2"
        elif f.suffix == ".ico":
            ctype = "image/x-icon"
        self._send_bytes(data, ctype)

    def _serve_file(self, run_id: str, rel: str, download: bool = False):
        rel = unquote(rel).replace("\\", "/")
        if rel.startswith("/") or ".." in rel:
            self._send_json({"error": "invalid path"}, 400)
            return
        f = RUNS_DIR / run_id / rel
        if not f.exists() or not f.is_file():
            self._send_json({"error": "文件不存在"}, 404)
            return
        data = f.read_bytes()
        ctype = "application/octet-stream"
        ext = f.suffix.lower()
        ct_map = {
            ".md": "text/markdown; charset=utf-8",
            ".txt": "text/plain; charset=utf-8",
            ".log": "text/plain; charset=utf-8",
            ".json": "application/json; charset=utf-8",
            ".csv": "text/csv; charset=utf-8",
            ".yaml": "text/yaml; charset=utf-8",
            ".yml": "text/yaml; charset=utf-8",
            ".tex": "text/x-tex; charset=utf-8",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".pdf": "application/pdf",
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        }
        ctype = ct_map.get(ext, ctype)
        headers = {}
        if download:
            from urllib.parse import quote
            fname = quote(f.name)
            headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{fname}"
        else:
            headers["Content-Disposition"] = "inline"
        self._send_bytes(data, ctype, extra_headers=headers)

    def _serve_sse(self, task_id: str):
        task = TASKS.get(task_id)
        if not task:
            self._send_json({"error": "task not found"}, 404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        # 先发送已有输出
        snap = task.snapshot()
        for item in snap["output"]:
            line = json.dumps(item, ensure_ascii=False)
            self.wfile.write(f"data: {line}\n\n".encode("utf-8"))
            self.wfile.flush()
        # 继续读队列直到结束
        try:
            while True:
                line = task.queue.get(timeout=60)
                if line is None:
                    break
                item = json.dumps({"ts": time.time(), "line": line}, ensure_ascii=False)
                self.wfile.write(f"data: {item}\n\n".encode("utf-8"))
                self.wfile.flush()
        except Exception:  # noqa: BLE001 - 客户端断开
            pass
        finally:
            try:
                self.wfile.write(b"event: done\ndata: {}\n\n")
                self.wfile.flush()
            except Exception:  # noqa: BLE001
                pass

    def _handle_upload_topic(self):
        """上传题目 yaml 文件，保存到 config/topics/。"""
        content_type = self.headers.get("Content-Type", "")
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        if "multipart/form-data" in content_type:
            # 解析 multipart
            boundary = content_type.split("boundary=")[1].strip()
            name, filename, data = self._parse_multipart(raw, boundary)
            if data is None:
                self._send_json({"error": "无法解析上传内容"}, 400)
                return
        else:
            # 原始内容（直接是 yaml 文本）
            filename = self.headers.get("X-Filename", "topic.yaml")
            data = raw

        if not filename:
            filename = "topic.yaml"
        filename = Path(filename).name  # 去路径
        if not (filename.endswith(".yaml") or filename.endswith(".yml") or filename.endswith(".json")):
            filename += ".yaml"

        topics_dir = ROOT / "config" / "topics"
        topics_dir.mkdir(parents=True, exist_ok=True)
        dest = topics_dir / filename
        dest.write_bytes(data)
        self._send_json({"ok": True, "file": filename, "id": dest.stem})

    def _handle_upload_data(self):
        """上传数据文件到指定运行目录的 data/ 下。"""
        content_type = self.headers.get("Content-Type", "")
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        run_id = urlparse(self.path).path and parse_qs(urlparse(self.path).query).get("run", [""])[0]
        # 从 query 读取
        run_id = parse_qs(urlparse(self.path).query).get("run", [""])[0]

        if "multipart/form-data" in content_type:
            boundary = content_type.split("boundary=")[1].strip()
            name, filename, data = self._parse_multipart(raw, boundary)
        else:
            filename = self.headers.get("X-Filename", "data.csv")
            data = raw

        if not filename:
            filename = "data.csv"
        filename = Path(filename).name
        data_dir = RUNS_DIR / run_id / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        dest = data_dir / filename
        dest.write_bytes(data)
        self._send_json({"ok": True, "file": filename, "run_id": run_id})

    def _handle_wizard_generate(self):
        """选题向导：根据方向 + 向导答案生成题目，写入 topic 文件并初始化运行目录。"""
        body = self._read_body()
        domain_id = body.get("domain_id", "")
        answers = body.get("answers", {}) or {}
        run_id = (body.get("run_id") or "").strip()
        mode = body.get("mode", "mock")
        seed = int(body.get("seed", 42))

        from gradswarm.core import config, wizard
        from gradswarm.core.schema import TopicCfg
        from gradswarm.core.store import ProjectStore

        # 1) 生成题目配置
        topic_dict = wizard.build_topic(domain_id, answers)
        topic = TopicCfg.model_validate(topic_dict)

        # 2) 写入 config/topics/ 供追溯与复用
        import yaml
        topics_dir = ROOT / "config" / "topics"
        topics_dir.mkdir(parents=True, exist_ok=True)
        topic_file = topics_dir / f"{topic.id}.yaml"
        topic_file.write_text(
            yaml.safe_dump(topic_dict, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )

        # 3) 确定 run_id（冲突时加时间戳后缀，避免覆盖已有项目）
        if not run_id:
            run_id = topic.id or f"run_{uuid.uuid4().hex[:8]}"
        run_dir = RUNS_DIR / run_id
        if run_dir.exists():
            run_id = f"{run_id}_{int(time.time())}"
            run_dir = RUNS_DIR / run_id

        # 4) 解析 profile 并初始化
        if mode == "mock":
            profile = "mock"
        else:
            env = config.load_env()
            models_cfg = config.load_models_cfg()
            profile, _ = config.resolve_profile(models_cfg, env, None)

        ProjectStore.create(topic, run_dir, mode=mode, seed=seed, profile=profile)

        self._send_json({
            "ok": True,
            "run_id": run_id,
            "topic_id": topic.id,
            "title": topic.title,
            "major": topic.major,
            "degree": topic.degree,
            "topic_file": f"config/topics/{topic.id}.yaml",
            "objectives": topic.objectives,
            "keywords": topic.keywords,
        })

    def _parse_multipart(self, raw: bytes, boundary: str):
        """极简 multipart 解析，返回 (field_name, filename, data)。"""
        delim = f"--{boundary}".encode("utf-8")
        parts = raw.split(delim)
        for part in parts:
            if b"\r\n\r\n" not in part and b"\n\n" not in part:
                continue
            if b"filename=" not in part:
                continue
            sep = b"\r\n\r\n" if b"\r\n\r\n" in part else b"\n\n"
            header, data = part.split(sep, 1)
            header_text = header.decode("utf-8", errors="replace")
            # 提取 filename
            filename = ""
            if "filename=" in header_text:
                f = header_text.split("filename=")[1].split(";")[0].strip().strip('"')
                filename = f
            # 提取 field name
            name = ""
            if "name=" in header_text:
                n = header_text.split("name=")[1].split(";")[0].strip().strip('"')
                name = n
            # 去掉结尾 \r\n
            data = data.rstrip(b"\r\n")
            return name, filename, data
        return "", "", None


def main():
    parser = argparse.ArgumentParser(description="gradswarm 图形化界面服务")
    parser.add_argument("--port", type=int, default=8765, help="端口（默认 8765）")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"gradswarm Web 界面已启动：http://{args.host}:{args.port}")
    print(f"仓库根目录：{ROOT}")
    print("按 Ctrl+C 停止。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
        server.shutdown()


if __name__ == "__main__":
    main()
