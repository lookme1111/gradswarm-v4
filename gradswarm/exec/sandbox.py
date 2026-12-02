"""Local execution sandbox for the design track (A2).

Runs locally produced scripts either via ``subprocess`` (default, zero setup) or
via ``docker`` when a docker daemon is available and requested. The sandbox
never installs packages and never opens a network channel on behalf of a
script; it only captures stdout/stderr, timing and exit code, and persists a
run log under ``logs/``.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from ..core.errors import GradswarmError


@dataclass
class ExecResult:
    """Outcome of one script execution."""

    exit_code: int
    stdout: str
    stderr: str
    duration_s: float
    log_path: Path
    cmd: str


IMAGE = os.environ.get("GRADSWARM_SANDBOX_IMAGE", "python:3.12-slim")


class Sandbox:
    """Execute generated code in an isolated local process.

    Parameters
    ----------
    run_dir:
        The current run directory; logs are written to ``<run_dir>/logs/``.
    mode:
        ``auto`` | ``subprocess`` | ``docker``. ``auto`` uses docker only when
        the daemon is reachable **and** ``GRADSWARM_SANDBOX_IMAGE`` (default
        ``python:3.12-slim``) already exists locally; otherwise it falls back
        to subprocess so a missing image can never masquerade as a code error.
    """

    def __init__(self, run_dir: Path, mode: str = "auto") -> None:
        self.run_dir = Path(run_dir)
        # 优先读 GRADSWARM_SANDBOX 环境变量；runner 通过 orchestrator 构造
        # Sandbox 时未显式传 mode，这里兜底读取，保证 docker daemon 未启动时
        # 也能回退到 subprocess。
        if mode == "auto":
            mode = os.environ.get("GRADSWARM_SANDBOX", "auto")
        self.mode = mode
        self._runtime = self._detect_runtime(mode)

    @staticmethod
    def _docker_daemon_ok() -> bool:
        """docker 二进制存在不代表 daemon 在运行；实际探测一次 ``docker info``。"""
        if not shutil.which("docker"):
            return False
        try:
            proc = subprocess.run(
                ["docker", "info"], capture_output=True, text=True, timeout=3, check=False
            )
            return proc.returncode == 0
        except (subprocess.TimeoutExpired, OSError):
            return False

    def _detect_runtime(self, mode: str) -> str:
        if mode == "subprocess":
            return "subprocess"
        # docker 二进制 + daemon 都在，不代表镜像已在本地：缺镜像时 docker run
        # 会先去拉取，断网或镜像名写错就变成 exit 125/2 的假失败。所以 auto
        # 档只在镜像可用时才走 docker，否则回退 subprocess。
        if self._docker_daemon_ok() and self._docker_image_ok():
            return "docker"
        return "subprocess"

    @staticmethod
    def _docker_image_ok() -> bool:
        try:
            proc = subprocess.run(
                ["docker", "image", "inspect", IMAGE],
                capture_output=True, text=True, timeout=5, check=False,
            )
            return proc.returncode == 0
        except (subprocess.TimeoutExpired, OSError):
            return False

    def runtime(self) -> str:
        """Active runtime: ``subprocess`` or ``docker``."""
        return self._runtime

    # ------------------------------------------------------------------ utils
    def _env(self) -> dict[str, str]:
        env = dict(os.environ)
        # Deterministic hash ordering; UTF-8 output regardless of locale.
        env["PYTHONHASHSEED"] = "0"
        env["PYTHONIOENCODING"] = "utf-8"
        return env

    def _write_log(
        self,
        tag: str,
        cmd: str,
        cwd: Path | None,
        exit_code: int,
        duration_s: float,
        stdout: str,
        stderr: str,
    ) -> Path:
        logs_dir = self.run_dir / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        log_path = logs_dir / f"{tag}.log"
        body = (
            f"# cmd: {cmd}\n"
            f"# cwd: {cwd or self.run_dir}\n"
            f"# exit_code: {exit_code}\n"
            f"# duration_s: {duration_s:.4f}\n"
            f"--- stdout ---\n{stdout}\n"
            f"--- stderr ---\n{stderr}\n"
        )
        log_path.write_text(body, encoding="utf-8")
        return log_path

    # ----------------------------------------------------------------- run
    def run_python(
        self,
        script: Path,
        *,
        args: list[str] | None = None,
        timeout: int = 120,
        cwd: Path | None = None,
        tag: str = "run",
    ) -> ExecResult:
        """Run a Python script and capture its outcome.

        On timeout the process is killed; ``exit_code`` is ``124``. The log
        file always exists, even when execution failed to start.
        """
        script = Path(script)
        args = list(args or [])
        if self._runtime == "docker":
            cwd = Path(cwd) if cwd else self.run_dir
            # 容器内只有 cwd 挂到了 /app，脚本可能在其子目录（artifacts/code/…），
            # 因此要传相对 /app 的路径，不能只传文件名。
            try:
                inner = script.resolve().relative_to(cwd.resolve()).as_posix()
            except ValueError:
                inner = script.name
            cmd_parts = [
                "docker", "run", "--rm", "--workdir", "/app",
                "-v", f"{cwd.resolve()}:/app", IMAGE,
                "python", inner, *args,
            ]
            result = self.run_command(cmd_parts, tag=tag, timeout=timeout, cwd=cwd)
            if result.exit_code in (125, 126, 127):
                # docker 自身报错（镜像缺失、挂载失败等），不代表脚本失败；
                # 退一步用本地解释器再跑一次，日志以这次为准。
                fallback = [sys.executable, str(script), *args]
                retry = self.run_command(fallback, tag=tag, timeout=timeout, cwd=cwd)
                retry.stderr = (
                    f"[sandbox] docker 启动失败（exit {result.exit_code}），已回退本地解释器\n"
                    + retry.stderr
                )
                return retry
            return result
        cmd_parts = [sys.executable, str(script), *args]
        return self.run_command(cmd_parts, tag=tag, timeout=timeout, cwd=cwd)

    def run_command(
        self,
        cmd_parts: list[str],
        *,
        timeout: int = 120,
        cwd: Path | None = None,
        tag: str = "run",
    ) -> ExecResult:
        """Run an arbitrary command (e.g. iverilog/vvp) and capture its outcome.

        Same capture semantics as ``run_python`` (stdout/stderr, timing, exit
        code, persistent log under ``logs/``), but the command list is given
        verbatim.
        """
        cwd = Path(cwd) if cwd else self.run_dir
        cmd = " ".join(str(p) for p in cmd_parts)
        started = time.perf_counter()
        stdout, stderr = "", ""
        exit_code: int | None = None

        try:
            proc = subprocess.run(
                cmd_parts,
                cwd=str(cwd),
                env=self._env(),
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            exit_code = proc.returncode
            stdout = proc.stdout or ""
            stderr = proc.stderr or ""
        except subprocess.TimeoutExpired as exc:
            exit_code = 124
            stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            stderr = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
            stderr += f"\n[sandbox] timed out after {timeout}s; process killed."
        except FileNotFoundError as exc:
            exit_code = 127
            stderr += f"\n[sandbox] executable not found: {exc}"
        except OSError as exc:  # pragma: no cover - defensive
            exit_code = 126
            stderr += f"\n[sandbox] os error: {exc}"

        duration_s = time.perf_counter() - started
        log_code = exit_code if exit_code is not None else -1
        log_path = self._write_log(tag, cmd, cwd, log_code, duration_s, stdout, stderr)
        return ExecResult(
            exit_code=exit_code if exit_code is not None else -1,
            stdout=stdout,
            stderr=stderr,
            duration_s=duration_s,
            log_path=log_path,
            cmd=cmd,
        )
