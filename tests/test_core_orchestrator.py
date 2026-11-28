"""Orchestrator 单元测试：鸭子类型 fake agent，离线 tmp_path，不碰 design/thesis/cli。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from gradswarm.core.errors import GradswarmError
from gradswarm.core.logbook import Logbook
from gradswarm.core.orchestrator import STAGES, Orchestrator
from gradswarm.core.router import ModelRouter
from gradswarm.core.schema import TopicCfg
from gradswarm.core.store import ProjectStore

MOCK_CFG = {
    "default_profile": "mock",
    "profiles": {"mock": {"is_mock": True, "tiers": {"main": {"provider": "mock"}}}},
}

VALID_SCOPE_PATCH = {
    "requirements": [
        {"id": f"R{i}", "text": f"需求{i}", "type": "functional"} for i in (1, 2, 3)
    ],
    "design": {
        "scope": {
            "in_scope": ["范围一", "范围二", "范围三"],
            "deliverables": ["系统", "报告"],
            "risks": [
                {"id": "RK1", "desc": "风险一", "mitigation": "缓解一"},
                {"id": "RK2", "desc": "风险二", "mitigation": "缓解二"},
            ],
        }
    },
}


class FakeResult:
    def __init__(self, patch: dict | None = None, artifacts: list | None = None,
                 issues: list | None = None):
        self.patch = patch or {}
        self.artifacts = artifacts or []
        self.issues = issues or []
        self.notes = ""
        self.source = "mock"


class FakeAgent:
    """鸭子类型假 agent：有 name/stage/run 即可被编排器调用。"""

    def __init__(self, stage: str, patch: dict | None = None,
                 issues: list | None = None, fail_first: bool = False):
        self.name = stage
        self.stage = stage
        self._patch = patch or {}
        self._issues = issues or []
        self.fail_first = fail_first
        self.calls = 0
        self.rework_issues: list | None = None

    def run(self, ctx) -> FakeResult:
        self.calls += 1
        if self.fail_first and self.calls == 1:
            return FakeResult(patch={}, issues=["schema: 首轮输出不合规"])
        self.rework_issues = ctx.profile.get("rework_issues")
        return FakeResult(patch=self._patch, issues=self._issues)


def _seed_valid_run(run_dir: Path) -> ProjectStore:
    """构造一个八道闸门全绿的初始 project（绕过 agent，直接落 patch）。"""
    topic = TopicCfg(id="demo", title="测试题目")
    store = ProjectStore.create(topic, run_dir, mode="mock", seed=42, profile="mock")

    store.apply_patch("scope", VALID_SCOPE_PATCH)
    store.apply_patch("survey", {
        "design": {"survey": {
            "approaches": [
                {"id": "A1", "name": "方案一", "relevance": "high", "citations": ["CT1"]},
                {"id": "A2", "name": "方案二", "relevance": "mid", "citations": ["CT1"]},
                {"id": "A3", "name": "方案三", "relevance": "low", "citations": []},
            ],
            "gaps": ["空白一", "空白二"],
            "conclusion": "倾向方案一",
        }},
        "thesis": {"citations": [{"id": "CT1", "exists": True}]},
    })
    store.apply_patch("architect", {
        "design": {
            "architecture": {
                "modules": [
                    {"id": f"M{i}", "name": f"模块{i}", "interfaces": [
                        {"id": f"IFM{i}", "name": "接口", "kind": "api", "contract": "c"},
                    ]} for i in (1, 2, 3, 4)
                ],
                "tech_stack": [
                    {"layer": "后端", "choice": "Python", "reason": "stdlib 够用"},
                    {"layer": "存储", "choice": "CSV", "reason": "零依赖"},
                ],
                "milestones": [
                    {"id": f"MS{i}", "week": i, "goal": "目标"} for i in (1, 2, 3)
                ],
            },
            "interfaces": [
                {"id": f"IF{i}", "name": "接口", "producer": "M1", "consumer": "M2"}
                for i in (1, 2, 3)
            ],
            "metrics": [
                {"id": f"MET{i}", "name": f"指标{i}", "target": "t", "unit": "u", "method": "m"}
                for i in (1, 2)
            ],
            "experiments": [{"id": "EXP1", "name": "实验一"}],
        }
    })

    code_dir = run_dir / "artifacts" / "code"
    code_dir.mkdir(parents=True, exist_ok=True)
    script = code_dir / "a.py"
    script.write_text("print('ok')\n", encoding="utf-8")
    store.add_artifacts([{"id": "ART1", "kind": "code", "path": str(script)}])

    store.apply_patch("runner", {
        "design": {
            "runs": [{"id": "RUN1", "cmd": "python a.py", "exit_code": 0}],
            "metrics": [
                {"id": "MET1", "name": "准确率", "target": "≥0.8", "unit": "%",
                 "method": "留出集评估", "value": 1.0,
                 "evidence": {"kind": "run", "ref": "RUN1"}},
                {"id": "MET2", "name": "待补", "target": "-", "unit": "s",
                 "method": "TODO-待填 后续测量", "value": None},
            ],
            "experiments": [
                {"id": "EXP1", "name": "实验一", "status": "done", "conclusion": "基线可用"},
            ],
        }
    })

    chap_dir = run_dir / "chapters"
    chap_dir.mkdir(parents=True, exist_ok=True)
    for no in ("1", "2", "3"):
        (chap_dir / f"{no}.md").write_text(f"# 第{no}章\n正文\n", encoding="utf-8")
    store.apply_patch("writer", {
        "thesis": {
            "claims": [
                {"id": f"C{i}", "chapter": str((i - 1) // 2 + 1), "text": "论点",
                 "evidence": {"kind": "metric", "ref": "MET1"}}
                for i in range(1, 7)
            ],
            "chapters": [
                {"no": no, "title": f"第{no}章", "file": f"chapters/{no}.md", "words": 801,
                 "claims": [f"C{(int(no) - 1) * 2 + 1}", f"C{(int(no) - 1) * 2 + 2}"]}
                for no in ("1", "2", "3")
            ],
        }
    })
    store.apply_patch("defender", {
        "thesis": {"defense": {
            "questions": [
                {"id": f"Q{i}", "q": f"问题{i}", "evidence_refs": ["MET1"]}
                for i in range(1, 11)
            ]
        }}
    })
    store.save()
    return store


def test_full_run_eight_stages_pass(tmp_path: Path) -> None:
    store = _seed_valid_run(tmp_path / "run")
    logbook = Logbook(store.root)
    agents = {stage: FakeAgent(stage) for stage in STAGES}
    orch = Orchestrator(store, ModelRouter(MOCK_CFG), {}, logbook, agents)

    outcome = orch.run()
    assert outcome["status"] == "done"
    assert outcome["blocked_at"] is None
    assert len(outcome["stages"]) == 8
    assert all(v["status"] == "pass" for v in outcome["stages"].values())

    project = store.project
    assert project.meta.stage == "done"
    assert project.meta.stages_done == STAGES
    for stage in STAGES:
        assert project.meta.gates[stage].status == "pass"
        assert project.meta.gates[stage].rounds >= 1

    # 日志落盘且事件可序列化
    assert "stage_pass" in logbook.stage_text("scope")
    json.dumps(orch.status(), ensure_ascii=False)


def test_gate_fail_stops_pipeline(tmp_path: Path) -> None:
    topic = TopicCfg(id="demo", title="测试题目")
    store = ProjectStore.create(topic, tmp_path / "run", "mock", 1, "mock")
    logbook = Logbook(store.root)
    agents = {stage: FakeAgent(stage) for stage in STAGES}
    orch = Orchestrator(store, ModelRouter(MOCK_CFG), {}, logbook, agents)

    outcome = orch.run()
    assert outcome["status"] == "fail"
    assert outcome["blocked_at"] == "scope"
    assert list(outcome["stages"].keys()) == ["scope"]

    scope_outcome = outcome["stages"]["scope"]
    assert scope_outcome["status"] == "fail"
    assert scope_outcome["rounds"] == 2
    assert scope_outcome["issues"]
    assert store.project.meta.stage == "blocked:scope"


def test_rework_reruns_agent_with_issues(tmp_path: Path) -> None:
    topic = TopicCfg(id="demo", title="测试题目")
    store = ProjectStore.create(topic, tmp_path / "run", "mock", 1, "mock")
    logbook = Logbook(store.root)
    scope_agent = FakeAgent("scope", patch=VALID_SCOPE_PATCH, fail_first=True)
    agents = {stage: FakeAgent(stage) for stage in STAGES}
    agents["scope"] = scope_agent
    orch = Orchestrator(store, ModelRouter(MOCK_CFG), {}, logbook, agents)

    outcome = orch.run_stage("scope")
    assert outcome["status"] == "pass"
    assert outcome["rounds"] == 2
    assert scope_agent.calls == 2
    assert scope_agent.rework_issues  # 第二轮拿到了上一轮的 issues


def test_unregistered_agent_raises_actionable(tmp_path: Path) -> None:
    topic = TopicCfg(id="demo", title="测试题目")
    store = ProjectStore.create(topic, tmp_path / "run", "mock", 1, "mock")
    orch = Orchestrator(store, ModelRouter(MOCK_CFG), {}, Logbook(store.root), {})
    with pytest.raises(GradswarmError) as exc:
        orch.run_stage("scope")
    assert "scope" in str(exc.value)
