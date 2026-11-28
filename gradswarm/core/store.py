"""ProjectStore：``project.json`` 的唯一读写入口。

职责：原子落盘、深合并补丁（list 整体替换、dict 递归合并）、产物哈希登记、
运行记录登记、加载时 schema_version 与 pydantic 双重校验。
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from gradswarm.core.errors import GradswarmError
from gradswarm.core.schema import (
    Artifact,
    HistoryEntry,
    Project,
    RunLog,
    RunMeta,
    TopicCfg,
)

SCHEMA_VERSION = "1.0"


def _repair_types(data: Any, errors: list[dict[str, Any]]) -> bool:
    """按 pydantic 报错位置做最小类型修补，返回是否改动过。

    第三方/免费端点的模型经常把数组写成字符串、把对象写成一句话；这里只做
    “形状纠偏”（str↔list↔dict、数字字符串转数字），不改语义，也不无中生有。
    """
    changed = False
    for err in errors:
        loc = tuple(err.get("loc") or ())
        kind = str(err.get("type") or "")
        if not loc:
            continue
        parent = data
        ok = True
        for key in loc[:-1]:
            if isinstance(parent, dict) and key in parent:
                parent = parent[key]
            elif isinstance(parent, list) and isinstance(key, int) and 0 <= key < len(parent):
                parent = parent[key]
            else:
                ok = False
                break
        if not ok:
            continue
        key = loc[-1]
        if not (isinstance(parent, dict) and key in parent):
            continue
        current = parent[key]

        def _join(value: Any) -> str:
            if isinstance(value, list):
                return "；".join(str(v) for v in value)
            if isinstance(value, dict):
                return json.dumps(value, ensure_ascii=False)
            return str(value)

        if kind == "string_type" and not isinstance(current, str):
            parent[key] = _join(current)
            changed = True
        elif kind == "list_type" and not isinstance(current, list):
            if isinstance(current, str):
                parent[key] = [current]
            elif isinstance(current, dict):
                flat: list[Any] = []
                for value in current.values():
                    flat.extend(value if isinstance(value, list) else [value])
                parent[key] = flat
            else:
                parent[key] = []
            changed = True
        elif kind in ("dict_type", "model_type") and not isinstance(current, dict):
            parent[key] = {}
            changed = True
        elif kind == "int_type":
            try:
                parent[key] = int(float(current))
                changed = True
            except (TypeError, ValueError):
                pass
        elif kind == "float_type":
            try:
                parent[key] = float(current)
                changed = True
            except (TypeError, ValueError):
                pass
        elif kind == "bool_type" and not isinstance(current, bool):
            parent[key] = str(current).strip().lower() in ("true", "1", "yes", "是")
            changed = True
    return changed


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """深合并：dict 递归合并，list / 标量一律整体替换。"""
    out = dict(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def _validation_message(exc: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in exc.errors()
    )


def _dedup_by_key(items: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    """按 key 去重，保留最后出现的条目（最新快照覆盖旧快照），顺序按首次出现。"""
    latest: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for item in items:
        item_key = str(item.get(key, ""))
        if item_key not in latest:
            order.append(item_key)
        latest[item_key] = item
    return [latest[k] for k in order]


class ProjectStore:
    """每次运行目录持有一个 store；``root`` 即 ``runs/<run_id>/``。"""

    def __init__(self, root: Path):
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)
        self._project: Project | None = None

    # ------------------------------------------------------------------ basics
    @property
    def root(self) -> Path:
        return self._root

    @property
    def project(self) -> Project:
        if self._project is None:
            raise GradswarmError("project 尚未初始化；请先执行 init 生成 project.json。")
        return self._project

    @property
    def project_path(self) -> Path:
        return self._root / "project.json"

    # ------------------------------------------------------------- constructors
    @classmethod
    def create(
        cls,
        topic: TopicCfg,
        run_dir: Path,
        mode: str,
        seed: int,
        profile: str,
    ) -> "ProjectStore":
        """新建一次运行：写初始 project.json 并落盘。"""
        store = cls(run_dir)
        store._project = Project(
            run=RunMeta(id=Path(run_dir).name, mode=mode, seed=seed, profile=profile),
            topic=topic,
        )
        store.save()
        return store

    @classmethod
    def load(cls, run_dir: Path) -> "ProjectStore":
        """从运行目录加载并校验 project.json；非法时抛 ``GradswarmError``。"""
        path = Path(run_dir) / "project.json"
        if not path.exists():
            raise GradswarmError(
                f"{path} 不存在；请先初始化运行目录："
                "python -m gradswarm init --topic config/topics/demo_airq.yaml --run-dir "
                f"{run_dir} [--mock]"
            )
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise GradswarmError(f"project.json 不是合法 JSON：{exc}；请恢复备份或重新 init。") from exc
        if not isinstance(data, dict):
            raise GradswarmError("project.json 顶层必须是对象；请重新 init。")
        version = data.get("schema_version")
        if version != SCHEMA_VERSION:
            raise GradswarmError(
                f"schema_version 不兼容：期望 {SCHEMA_VERSION}，实际 {version!r}；"
                "请用当前版本平台重新 init 生成 project.json。"
            )
        # 历史 project.json 里可能已有重复登记：加载时按路径/id 折叠归一。
        design = data.get("design")
        if isinstance(design, dict):
            if isinstance(design.get("artifacts"), list):
                design["artifacts"] = _dedup_by_key(design["artifacts"], "path")
            if isinstance(design.get("runs"), list):
                design["runs"] = _dedup_by_key(design["runs"], "id")
        try:
            project = Project.model_validate(data)
        except ValidationError as exc:
            raise GradswarmError(f"project.json 校验失败：{_validation_message(exc)}") from exc
        store = cls(run_dir)
        store._project = project
        return store

    # -------------------------------------------------------------------- save
    def save(self) -> None:
        """原子写 project.json：先写临时文件，再 ``os.replace`` 替换。"""
        self._root.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            self.project.model_dump(mode="json"), ensure_ascii=False, indent=2
        )
        tmp = self.project_path.with_suffix(".json.tmp")
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, self.project_path)

    # ------------------------------------------------------------------- patch
    def apply_patch(self, stage: str, patch: dict[str, Any]) -> Project:
        """深合并补丁进 project，并在 ``meta.history`` 追加一条记录。

        - dict 字段递归合并；list / 标量整体替换。
        - ``meta`` 由 orchestrator 独占，补丁里的 meta 键会被忽略。
        """
        if not isinstance(patch, dict):
            raise GradswarmError(f"stage {stage} 的补丁必须是 dict，实际 {type(patch).__name__}。")
        merged = self.project.model_dump(mode="json")
        clean = {k: v for k, v in patch.items() if k != "meta"}
        merged = _merge(merged, clean)
        # agent 带回的快照里可能自带重复条目：按路径/id 折叠，不同路径的条目保留。
        merged_design = merged.get("design")
        if isinstance(merged_design, dict):
            if isinstance(merged_design.get("artifacts"), list):
                merged_design["artifacts"] = _dedup_by_key(merged_design["artifacts"], "path")
            if isinstance(merged_design.get("runs"), list):
                merged_design["runs"] = _dedup_by_key(merged_design["runs"], "id")
        try:
            for _ in range(5):
                try:
                    project = Project.model_validate(merged)
                    break
                except ValidationError as exc:
                    if not _repair_types(merged, exc.errors()):
                        raise
            else:
                project = Project.model_validate(merged)
        except ValidationError as exc:
            raise GradswarmError(
                f"stage {stage} 补丁合并后校验失败：{_validation_message(exc)}"
            ) from exc
        project.meta.history.append(HistoryEntry(stage=stage, action="patch", note=""))
        self._project = project
        return project

    # --------------------------------------------------------------- artifacts
    def relpath(self, p: Path) -> str:
        """返回相对 run 目录的 posix 路径；绝对路径在根内则换算，否则原样 posix。"""
        pp = Path(p)
        if pp.is_absolute():
            try:
                return pp.resolve().relative_to(self._root.resolve()).as_posix()
            except ValueError:
                return pp.as_posix()
        return pp.as_posix()

    def add_artifacts(self, arts: list[Any]) -> list[Artifact]:
        """登记产物（幂等）：读取文件算 sha256/bytes，path 存相对 run 目录的 posix 路径。

        - 同一路径重复登记：原地更新已有条目的 sha256/bytes/created_at/produced_by，不新增；
        - id 冲突但路径不同：保留既有记录，记一条 history 警告，不静默覆盖；
        - 其余情况追加新条目。
        """
        added: list[Artifact] = []
        artifacts = self.project.design.artifacts
        for art in arts:
            data = art.model_dump(mode="json") if isinstance(art, Artifact) else dict(art)
            raw_path = str(data.get("path", ""))
            resolved = Path(raw_path)
            if not resolved.is_absolute():
                resolved = self._root / resolved
            if resolved.exists():
                blob = resolved.read_bytes()
                data["sha256"] = _sha256_bytes(blob)
                data["bytes"] = len(blob)
            norm_path = self.relpath(resolved)
            data["path"] = norm_path
            try:
                artifact = Artifact.model_validate(data)
            except ValidationError as exc:
                raise GradswarmError(f"产物登记失败：{_validation_message(exc)}") from exc

            existing = next((a for a in artifacts if a.path == norm_path), None)
            if existing is not None:  # 同路径：原地更新，保留既有 id
                existing.sha256 = artifact.sha256
                existing.bytes = artifact.bytes
                existing.created_at = artifact.created_at
                existing.produced_by = artifact.produced_by
                existing.kind = artifact.kind
                added.append(existing)
                continue

            id_clash = next((a for a in artifacts if a.id == artifact.id), None)
            if id_clash is not None:  # id 冲突但路径不同：保留既有，警告并跳过
                self.project.meta.history.append(HistoryEntry(
                    stage="store",
                    action="warn",
                    note=(
                        f"产物 id {artifact.id} 路径冲突：保留既有 {id_clash.path}，"
                        f"跳过重复登记的 {norm_path}；请勿复用同一 id 指向不同文件。"
                    ),
                ))
                continue

            artifacts.append(artifact)
            added.append(artifact)
        return added

    def get_artifact(self, aid: str) -> Artifact:
        """按 id 取产物；找不到抛 ``GradswarmError``。"""
        for art in self.project.design.artifacts:
            if art.id == aid:
                return art
        raise GradswarmError(f"产物 {aid} 不存在；请核对 artifacts 里的 id 后重试。")

    # --------------------------------------------------------------------- runs
    def register_run(self, run: RunLog | dict[str, Any]) -> RunLog:
        """登记执行记录（幂等）：同一 run id 原地更新，不重复追加。"""
        record = RunLog.model_validate(run) if not isinstance(run, RunLog) else run
        runs = self.project.design.runs
        existing = next((r for r in runs if r.id == record.id), None)
        if existing is not None:
            existing.cmd = record.cmd
            existing.exit_code = record.exit_code
            existing.duration_s = record.duration_s
            existing.log_path = record.log_path
            existing.stdout_tail = record.stdout_tail
            existing.started_at = record.started_at
            return existing
        runs.append(record)
        return record
