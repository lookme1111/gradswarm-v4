"""ProjectStore 单元测试：离线、tmp_path，只依赖 core/schema 契约。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from gradswarm.core.errors import GradswarmError
from gradswarm.core.schema import RunLog, TopicCfg
from gradswarm.core.store import ProjectStore


def _topic() -> TopicCfg:
    return TopicCfg(id="demo", title="测试题目", major="计算机")


def test_create_and_roundtrip(tmp_path: Path) -> None:
    run_dir = tmp_path / "r1"
    store = ProjectStore.create(_topic(), run_dir, mode="mock", seed=7, profile="mock")
    assert store.project.run.seed == 7
    assert (run_dir / "project.json").exists()

    reloaded = ProjectStore.load(run_dir)
    assert reloaded.project.topic.title == "测试题目"
    assert reloaded.project.run.id == "r1"
    # 中文必须原样保留（ensure_ascii=False）
    raw = (run_dir / "project.json").read_text(encoding="utf-8")
    assert "测试题目" in raw


def test_apply_patch_deep_merge_lists_replaced(tmp_path: Path) -> None:
    store = ProjectStore.create(_topic(), tmp_path / "r", "mock", 1, "mock")
    store.apply_patch("scope", {
        "requirements": [{"id": "R1", "text": "需求一", "type": "functional"}],
        "design": {"scope": {"in_scope": ["x"], "deliverables": ["d1"]}},
    })
    store.apply_patch("scope", {
        "design": {"scope": {"in_scope": ["y", "z"]}},  # list 整体替换
    })

    project = store.project
    assert [r.id for r in project.requirements] == ["R1"]  # 顶层 list 保留
    assert project.design.scope.in_scope == ["y", "z"]      # list 被替换
    assert project.design.scope.deliverables == ["d1"]     # dict 递归合并保留
    assert len(project.meta.history) == 2
    assert project.meta.history[-1].stage == "scope"


def test_apply_patch_invalid_raises_with_field(tmp_path: Path) -> None:
    store = ProjectStore.create(_topic(), tmp_path / "r", "mock", 1, "mock")
    with pytest.raises(GradswarmError) as exc:
        store.apply_patch("scope", {"requirements": [{"id": "R1"}]})  # 缺 text
    message = str(exc.value)
    assert "requirements" in message
    assert "text" in message


def test_add_artifacts_hashes_file(tmp_path: Path) -> None:
    run_dir = tmp_path / "r"
    store = ProjectStore.create(_topic(), run_dir, "mock", 1, "mock")
    code_dir = run_dir / "artifacts" / "code"
    code_dir.mkdir(parents=True)
    script = code_dir / "a.py"
    script.write_text("print('hi')\n", encoding="utf-8")

    arts = store.add_artifacts([{
        "id": "ART1", "kind": "code", "path": str(script), "produced_by": "builder",
    }])
    assert len(arts) == 1
    art = arts[0]
    expected = hashlib.sha256(script.read_bytes()).hexdigest()
    assert art.sha256 == expected
    assert art.bytes == len(script.read_bytes())
    assert art.path == Path("artifacts/code/a.py").as_posix()

    fetched = store.get_artifact("ART1")
    assert fetched.id == "ART1"


def test_get_artifact_missing(tmp_path: Path) -> None:
    store = ProjectStore.create(_topic(), tmp_path / "r", "mock", 1, "mock")
    with pytest.raises(GradswarmError, match="ART9"):
        store.get_artifact("ART9")


def test_register_run(tmp_path: Path) -> None:
    store = ProjectStore.create(_topic(), tmp_path / "r", "mock", 1, "mock")
    store.register_run(RunLog(id="RUN1", cmd="python a.py", exit_code=0))
    assert store.project.design.runs[0].exit_code == 0


def test_add_artifacts_idempotent_by_path(tmp_path: Path) -> None:
    store = ProjectStore.create(_topic(), tmp_path / "r", "mock", 1, "mock")
    code_dir = store.root / "artifacts" / "code"
    code_dir.mkdir(parents=True)
    script = code_dir / "a.py"
    script.write_text("v1\n", encoding="utf-8")

    for _ in range(3):
        store.add_artifacts([{"id": "ART1", "kind": "code", "path": str(script)}])
    assert len(store.project.design.artifacts) == 1

    # 文件更新后重复登记：原地更新为最新 sha，不新增条目
    script.write_text("v2-content\n", encoding="utf-8")
    store.add_artifacts([{"id": "ART1", "kind": "code", "path": str(script)}])
    assert len(store.project.design.artifacts) == 1
    art = store.project.design.artifacts[0]
    assert art.sha256 == hashlib.sha256(script.read_bytes()).hexdigest()
    assert art.bytes == len(script.read_bytes())


def test_add_artifacts_keeps_distinct_paths(tmp_path: Path) -> None:
    store = ProjectStore.create(_topic(), tmp_path / "r", "mock", 1, "mock")
    code_dir = store.root / "artifacts" / "code"
    code_dir.mkdir(parents=True)
    a = code_dir / "a.py"
    b = code_dir / "b.py"
    a.write_text("print('a')\n", encoding="utf-8")
    b.write_text("print('b')\n", encoding="utf-8")
    store.add_artifacts([
        {"id": "ART1", "kind": "code", "path": str(a)},
        {"id": "ART2", "kind": "code", "path": str(b)},
    ])
    assert len(store.project.design.artifacts) == 2
    assert {x.path for x in store.project.design.artifacts} == {
        "artifacts/code/a.py", "artifacts/code/b.py"
    }


def test_add_artifacts_id_conflict_keeps_existing(tmp_path: Path) -> None:
    store = ProjectStore.create(_topic(), tmp_path / "r", "mock", 1, "mock")
    code_dir = store.root / "artifacts" / "code"
    code_dir.mkdir(parents=True)
    a = code_dir / "a.py"
    b = code_dir / "b.py"
    a.write_text("print('a')\n", encoding="utf-8")
    b.write_text("print('b')\n", encoding="utf-8")
    store.add_artifacts([{"id": "ART1", "kind": "code", "path": str(a)}])
    # 同一 id 指向不同文件：保留既有条目，记警告，不覆盖
    store.add_artifacts([{"id": "ART1", "kind": "code", "path": str(b)}])
    assert len(store.project.design.artifacts) == 1
    assert store.project.design.artifacts[0].path == "artifacts/code/a.py"
    assert any(h.action == "warn" for h in store.project.meta.history)


def test_register_run_idempotent_by_id(tmp_path: Path) -> None:
    store = ProjectStore.create(_topic(), tmp_path / "r", "mock", 1, "mock")
    store.register_run(RunLog(id="RUN1", cmd="python a.py", exit_code=0, duration_s=1.2))
    store.register_run(RunLog(id="RUN1", cmd="python a.py --retry", exit_code=1, duration_s=3.4))
    assert len(store.project.design.runs) == 1
    run = store.project.design.runs[0]
    assert run.exit_code == 1
    assert run.duration_s == 3.4
    assert run.cmd == "python a.py --retry"


def test_load_folds_historical_duplicates(tmp_path: Path) -> None:
    run_dir = tmp_path / "r"
    run_dir.mkdir()
    topic = _topic().model_dump(mode="json")
    payload = {
        "schema_version": "1.0",
        "run": {"id": "r", "mode": "mock", "seed": 1, "profile": "mock"},
        "topic": topic,
        "design": {
            "artifacts": [
                {"id": "ART1", "kind": "code", "path": "artifacts/code/a.py", "sha256": "x", "bytes": 1},
                {"id": "ART1", "kind": "code", "path": "artifacts/code/a.py", "sha256": "y", "bytes": 2},
                {"id": "ART2", "kind": "code", "path": "artifacts/code/b.py", "sha256": "z", "bytes": 3},
            ],
            "runs": [
                {"id": "RUN1", "exit_code": 0},
                {"id": "RUN1", "exit_code": 1},
            ],
        },
    }
    (run_dir / "project.json").write_text(json.dumps(payload), encoding="utf-8")
    store = ProjectStore.load(run_dir)
    assert len(store.project.design.artifacts) == 2
    assert store.project.design.artifacts[0].sha256 == "y"  # 保留最后一条
    assert len(store.project.design.runs) == 1
    assert store.project.design.runs[0].exit_code == 1


def test_relpath(tmp_path: Path) -> None:
    store = ProjectStore.create(_topic(), tmp_path / "r", "mock", 1, "mock")
    nested = tmp_path / "r" / "artifacts" / "x.log"
    nested.parent.mkdir(parents=True)
    nested.write_text("x", encoding="utf-8")
    assert store.relpath(nested) == "artifacts/x.log"
    assert store.relpath(Path("artifacts/y.log")) == "artifacts/y.log"


def test_load_missing_file_raises_actionable(tmp_path: Path) -> None:
    with pytest.raises(GradswarmError) as exc:
        ProjectStore.load(tmp_path / "empty")
    assert "init" in str(exc.value)


def test_load_bad_schema_version(tmp_path: Path) -> None:
    run_dir = tmp_path / "r"
    run_dir.mkdir()
    (run_dir / "project.json").write_text(
        json.dumps({"schema_version": "0.9", "run": {}, "topic": {}}), encoding="utf-8"
    )
    with pytest.raises(GradswarmError, match="schema_version"):
        ProjectStore.load(run_dir)


def test_load_validation_error_names_field(tmp_path: Path) -> None:
    run_dir = tmp_path / "r"
    run_dir.mkdir()
    (run_dir / "project.json").write_text(
        json.dumps({"schema_version": "1.0", "run": {}, "topic": {}}), encoding="utf-8"
    )
    with pytest.raises(GradswarmError) as exc:
        ProjectStore.load(run_dir)
    assert "run" in str(exc.value) or "topic" in str(exc.value)
