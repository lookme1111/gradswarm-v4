"""Offline fakes for design-track tests.

These fakes stand in for the parallel-developed ``core/store.py``, router and
logbook. They implement only the contract the design track relies on; no
network or real provider is touched.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from gradswarm.agents.base import Context
from gradswarm.core.schema import (
    Constraints,
    DesignTrack,
    Project,
    Requirement,
    RunMeta,
    ThesisTrack,
    TopicCfg,
)


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> None:
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value


class FakeLogbook:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict]] = []

    def log(self, stage: str, event: str, **fields: Any) -> None:
        self.events.append((stage, event, fields))

    def stage_text(self, stage: str) -> str:
        return ""


class FakeRouter:
    is_mock = True

    def info(self) -> dict:
        return {"profile": "mock", "provider": "mock", "model": "mock-main", "is_mock": True}

    def complete(self, **_: Any) -> str:  # pragma: no cover - never called in mock
        raise RuntimeError("live provider must not be used in offline tests")


class FakeStore:
    def __init__(self, project: Project, run_dir: Path) -> None:
        self.project = project
        self.run_dir = run_dir

    def relpath(self, p: Path) -> str:
        p = Path(p)
        try:
            return p.relative_to(self.run_dir).as_posix()
        except ValueError:
            return p.as_posix()

    def apply_patch(self, stage: str, patch: dict) -> Project:
        patch = dict(patch)
        if "requirements" in patch:
            self.project.requirements = [Requirement(**r) for r in patch["requirements"]]
        design = patch.get("design")
        if design:
            current = self.project.design.model_dump()
            _deep_merge(current, design)
            self.project.design = DesignTrack(**current)
        thesis = patch.get("thesis")
        if thesis:
            current = self.project.thesis.model_dump()
            _deep_merge(current, thesis)
            self.project.thesis = ThesisTrack(**current)
        return self.project

    def add_artifacts(self, arts: list) -> list:
        from gradswarm.core.schema import Artifact

        wrapped = [a if isinstance(a, Artifact) else Artifact(**a) for a in arts]
        existing_ids = {a.id for a in self.project.design.artifacts}
        wrapped = [a for a in wrapped if a.id not in existing_ids]
        self.project.design.artifacts.extend(wrapped)
        return wrapped

    def register_run(self, run: Any) -> None:
        self.project.design.runs.append(run)


def make_topic() -> TopicCfg:
    return TopicCfg(
        id="demo_airq",
        title="基于多源公开数据的城市空气质量短时预测与可视化系统",
        title_en="Demo Forecasting System",
        major="计算机科学与技术",
        keywords=["空气质量", "时间序列", "短时预测"],
        background="公开数据分散，缺少低成本可复现的短时预测原型。",
        problem="普通 PC、无 GPU、无商业接口条件下构建可评估的预测原型。",
        objectives=[
            "完成数据采集与清洗流水线，形成可复现数据集",
            "实现基线与改进两类预测器并对比误差",
            "提供可视化与一键复现脚本",
        ],
        constraints=Constraints(weeks=16, budget_cny=0, hardware=["普通笔记本", "无独立显卡"]),
        evaluation={"primary_metric": "MAE", "secondary_metric": "RMSE", "unit": "AQI"},
        data_sources=[{"synthetic": "演示用合成序列，明确标注为合成数据"}],
    )


@pytest.fixture()
def ctx(tmp_path: Path) -> Context:
    project = Project(run=RunMeta(id="demo", mode="mock", seed=42), topic=make_topic())
    store = FakeStore(project, tmp_path)
    return Context(
        store=store,
        router=FakeRouter(),
        profile={},
        run_dir=tmp_path,
        logbook=FakeLogbook(),
        sandbox=None,
    )
