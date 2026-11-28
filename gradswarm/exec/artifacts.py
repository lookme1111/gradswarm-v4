"""Artifact registration and verification helpers for the design track (A2).

Every produced file is registered as a :class:`~gradswarm.core.schema.Artifact`
with a relative path, size and sha256 digest. Code artifacts are additionally
checked: the file must exist, compile under ``py_compile`` and its digest must
still match the recorded one.
"""
from __future__ import annotations

import hashlib
import py_compile
import tempfile
from pathlib import Path

from ..core.errors import GradswarmError
from ..core.schema import Artifact


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _rel(run_dir: Path, path: Path) -> str:
    path = Path(path)
    try:
        return path.relative_to(run_dir).as_posix()
    except ValueError:
        return path.as_posix()


def register_text(
    artifact_id: str,
    kind: str,
    rel_path: str,
    text: str,
    produced_by: str,
    run_dir: Path,
) -> Artifact:
    """Write ``text`` under ``<run_dir>/<rel_path>`` and register it."""
    run_dir = Path(run_dir)
    target = run_dir / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    # newline="\n" 防止 Windows 下 \n -> \r\n 转换导致 sha256 与内存 text 不一致
    target.write_text(text, encoding="utf-8", newline="\n")
    return Artifact(
        id=artifact_id,
        kind=kind,  # type: ignore[arg-type]
        path=rel_path,
        produced_by=produced_by,
        sha256=sha256_text(text),
        bytes=len(text.encode("utf-8")),
    )


def register_file(
    artifact_id: str,
    kind: str,
    path: Path | str,
    produced_by: str,
    run_dir: Path,
) -> Artifact:
    """Register an existing file; digest and size are read from disk."""
    run_dir = Path(run_dir)
    path = Path(path)
    if not path.exists():
        raise GradswarmError(f"artifact file missing: {path}")
    digest = sha256_file(path)
    return Artifact(
        id=artifact_id,
        kind=kind,  # type: ignore[arg-type]
        path=_rel(run_dir, path),
        produced_by=produced_by,
        sha256=digest,
        bytes=path.stat().st_size,
    )


def next_artifact_id(existing: list[Artifact | dict]) -> str:
    """Return the next free ``ART<n>`` id, continuing from the list.

    Accepts both ``Artifact`` models and plain dicts.
    """
    n = 0
    for art in existing:
        aid = art.id if hasattr(art, "id") else art.get("id", "")
        if isinstance(aid, str) and aid.startswith("ART"):
            try:
                n = max(n, int(aid[3:]))
            except ValueError:
                continue
    return f"ART{n + 1}"


def validate_code_artifacts(
    artifacts: list[Artifact], run_dir: Path
) -> list[dict[str, str]]:
    """Check every ``kind=code`` artifact.

    Returns a list of issues ``{severity, code, message}``; empty means pass.
    """
    issues: list[dict[str, str]] = []
    run_dir = Path(run_dir)
    for art in artifacts:
        kind = art.kind if hasattr(art, "kind") else art.get("kind")
        aid = art.id if hasattr(art, "id") else art.get("id", "")
        path_str = art.path if hasattr(art, "path") else art.get("path", "")
        recorded = art.sha256 if hasattr(art, "sha256") else art.get("sha256", "")
        if kind != "code":
            continue
        path = run_dir / path_str
        if not path.exists():
            issues.append(
                {"severity": "blocker", "code": "artifact-missing",
                 "message": f"{aid}: code file not found at {path_str}"}
            )
            continue
        digest = sha256_file(path)
        if recorded and digest != recorded:
            issues.append(
                {"severity": "blocker", "code": "artifact-hash-mismatch",
                 "message": f"{aid}: sha256 mismatch at {path_str}"}
            )
        # 仅对 Python 源码做 py_compile；HTML/Verilog 等其它语言只校验存在性与哈希。
        if path.suffix == ".py":
            try:
                # Windows 兼容：不使用已被 NamedTemporaryFile 占用的文件句柄作为
                # cfile 目标（py_compile 内部会 move，句柄未关闭会触发 WinError 5）。
                # 改用独立临时目录，编译产物由 py_compile 自行管理。
                with tempfile.TemporaryDirectory() as td:
                    tmp_dir = Path(td)
                    # 传入 doraise，cfile 用不存在于句柄中的路径
                    py_compile.compile(str(path), cfile=str(tmp_dir / "out.pyc"), doraise=True)
            except py_compile.PyCompileError as exc:
                issues.append(
                    {"severity": "blocker", "code": "artifact-compile-failed",
                     "message": f"{aid}: py_compile failed: {str(exc)[:200]}"}
                )
    return issues
