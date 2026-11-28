"""八道闸门单元测试：空项目必须拦住并说清缺什么；补齐后必须放行。"""
from __future__ import annotations

from pathlib import Path

from gradswarm.core.gates import GATES, check
from gradswarm.core.schema import (
    Approach,
    Chapter,
    Citation,
    Claim,
    DefenseQuestion,
    Evidence,
    Experiment,
    Iface,
    InterfaceSpec,
    Metric,
    Milestone,
    Module,
    Project,
    Requirement,
    Risk,
    RunLog,
    RunMeta,
    TechChoice,
    TopicCfg,
)


def _project() -> Project:
    return Project(run=RunMeta(id="r", seed=1), topic=TopicCfg(id="t", title="测试题目"))


def test_empty_project_blocked_on_every_gate() -> None:
    project = _project()
    for stage in GATES:
        issues = check(stage, project)
        if stage == "reviewer":
            # 没有 open blocker 时 reviewer 天然放行，不视为缺陷
            assert issues == []
            continue
        assert issues, f"{stage} 空项目应当被拦住"
        for issue in issues:
            assert issue.stage == stage
            assert issue.code
            assert issue.message.strip()
            assert issue.severity in ("blocker", "major", "minor")
            assert "请" in issue.message or "需" in issue.message


def test_scope_gate_passes_when_filled() -> None:
    p = _project()
    p.requirements = [
        Requirement(id=f"R{i}", text=f"需求{i}", type="functional") for i in (1, 2, 3)
    ]
    p.design.scope.in_scope = ["范围一", "范围二", "范围三"]
    p.design.scope.deliverables = ["系统", "报告"]
    p.design.scope.risks = [Risk(id="RK1", desc="风险一", mitigation="缓解一"),
                            Risk(id="RK2", desc="风险二", mitigation="缓解二")]
    assert check("scope", p) == []


def test_survey_gate_passes_when_filled() -> None:
    p = _project()
    p.thesis.citations = [Citation(id="CT1", exists=True)]
    p.design.survey.approaches = [
        Approach(id="A1", name="方案一", relevance="high", citations=["CT1"]),
        Approach(id="A2", name="方案二", relevance="mid", citations=["CT1"]),
        Approach(id="A3", name="方案三", relevance="low", citations=[]),
    ]
    p.design.survey.gaps = ["空白一", "空白二"]
    p.design.survey.conclusion = "倾向方案一"
    assert check("survey", p) == []


def test_survey_flag_dead_citation() -> None:
    p = _project()
    p.thesis.citations = [Citation(id="CT1", exists=False)]
    p.design.survey.approaches = [
        Approach(id="A1", name="一", relevance="high", citations=["CT1"]),
        Approach(id="A2", name="二", relevance="high", citations=["CT1"]),
        Approach(id="A3", name="三", relevance="mid", citations=[]),
    ]
    p.design.survey.gaps = ["g1", "g2"]
    p.design.survey.conclusion = "结"
    issues = check("survey", p)
    assert any(i.code == "CITATION_DEAD" for i in issues)


def test_architect_gate_passes_when_filled() -> None:
    p = _project()
    p.design.architecture.modules = [
        Module(id=f"M{i}", name=f"模块{i}",
               interfaces=[InterfaceSpec(id=f"IFM{i}", name="接口", kind="api", contract="c")])
        for i in (1, 2, 3, 4)
    ]
    p.design.interfaces = [
        Iface(id=f"IF{i}", name="接口", producer="M1", consumer="M2") for i in (1, 2, 3)
    ]
    p.design.architecture.tech_stack = [
        TechChoice(layer="后端", choice="Python", reason="stdlib 够用"),
        TechChoice(layer="存储", choice="CSV", reason="零依赖"),
    ]
    p.design.metrics = [
        Metric(id=f"MET{i}", name=f"指标{i}", target="t", unit="u", method="m")
        for i in (1, 2)
    ]
    p.design.architecture.milestones = [
        Milestone(id=f"MS{i}", week=i, goal="目标") for i in (1, 2, 3)
    ]
    p.design.experiments = [Experiment(id="EXP1", name="实验一")]
    assert check("architect", p) == []


def test_builder_gate_passes_with_compilable_code(tmp_path: Path) -> None:
    p = _project()
    code_dir = tmp_path / "artifacts" / "code"
    code_dir.mkdir(parents=True)
    script = code_dir / "a.py"
    script.write_text("print('ok')\n", encoding="utf-8")
    from gradswarm.core.schema import Artifact
    p.design.artifacts = [Artifact(id="ART1", kind="code", path="artifacts/code/a.py")]
    assert check("builder", p, root=tmp_path) == []


def test_builder_gate_flags_bad_syntax(tmp_path: Path) -> None:
    p = _project()
    code_dir = tmp_path / "artifacts" / "code"
    code_dir.mkdir(parents=True)
    (code_dir / "bad.py").write_text("def (:", encoding="utf-8")
    from gradswarm.core.schema import Artifact
    p.design.artifacts = [Artifact(id="ART1", kind="code", path="artifacts/code/bad.py")]
    issues = check("builder", p, root=tmp_path)
    assert any(i.code == "CODE_COMPILE" for i in issues)


def test_runner_gate_passes_when_traced() -> None:
    p = _project()
    p.design.runs = [RunLog(id="RUN1", exit_code=0)]
    p.design.metrics = [
        Metric(id="MET1", name="准确率", value=1.0,
               evidence=Evidence(kind="run", ref="RUN1")),
        Metric(id="MET2", name="待补", value=None, method="TODO-待填 后续测量"),
    ]
    p.design.experiments = [Experiment(id="EXP1", name="实验", status="done", conclusion="结论")]
    assert check("runner", p) == []


def test_runner_gate_flags_failed_run() -> None:
    p = _project()
    p.design.runs = [RunLog(id="RUN1", exit_code=1)]
    p.design.metrics = [Metric(
        id="MET1", name="m", value=1.0, evidence=Evidence(kind="run", ref="RUN1"))]
    p.design.experiments = [Experiment(id="EXP1", name="e", status="failed", conclusion="c")]
    issues = check("runner", p)
    assert any(i.code == "RUN_FAILED" for i in issues)


def _write_chapter_files(p: Project, root: Path) -> None:
    chap_dir = root / "chapters"
    chap_dir.mkdir(parents=True, exist_ok=True)
    for no in ("1", "2", "3"):
        (chap_dir / f"{no}.md").write_text("# 章 " + no + "\n正文\n", encoding="utf-8")


def test_writer_gate_passes_when_filled(tmp_path: Path) -> None:
    p = _project()
    p.design.metrics = [Metric(id="MET1", name="m")]
    _write_chapter_files(p, tmp_path)
    claims = [
        Claim(id=f"C{i}", chapter=str((i - 1) // 2 + 1), text="论点",
              evidence=Evidence(kind="metric", ref="MET1"))
        for i in range(1, 7)
    ]
    p.thesis.claims = claims
    p.thesis.chapters = [
        Chapter(no=no, title=f"第{no}章", file=f"chapters/{no}.md", words=801,
                claims=[f"C{(int(no) - 1) * 2 + 1}", f"C{(int(no) - 1) * 2 + 2}"])
        for no in ("1", "2", "3")
    ]
    assert check("writer", p, root=tmp_path) == []


def test_writer_gate_flags_broken_claim_evidence(tmp_path: Path) -> None:
    p = _project()
    _write_chapter_files(p, tmp_path)
    p.thesis.claims = [
        Claim(id="C1", chapter="1", text="论点", evidence=Evidence(kind="metric", ref="MET9")),
        Claim(id="C2", chapter="1", text="论点", evidence=Evidence(kind="metric", ref="MET9")),
    ]
    p.thesis.chapters = [
        Chapter(no="1", title="一", file="chapters/1.md", words=801, claims=["C1", "C2"]),
        Chapter(no="2", title="二", file="chapters/2.md", words=801, claims=[]),
        Chapter(no="3", title="三", file="chapters/3.md", words=801, claims=[]),
    ]
    issues = check("writer", p, root=tmp_path)
    assert any(i.code == "CLAIM_EVIDENCE" for i in issues)


def test_writer_gate_flags_missing_file(tmp_path: Path) -> None:
    p = _project()
    p.thesis.chapters = [
        Chapter(no="1", title="一", file="chapters/1.md", words=801, claims=[]),
        Chapter(no="2", title="二", file="chapters/2.md", words=801, claims=[]),
        Chapter(no="3", title="三", file="chapters/3.md", words=801, claims=[]),
    ]
    issues = check("writer", p, root=tmp_path)
    assert any(i.code == "CHAPTER_FILE" for i in issues)


def test_reviewer_gate_passes_without_open_blocker() -> None:
    p = _project()
    assert check("reviewer", p) == []


def test_reviewer_gate_flags_open_blocker() -> None:
    from gradswarm.core.schema import ReviewIssue, Review
    p = _project()
    p.thesis.review = Review(issues=[
        ReviewIssue(id="RV1", severity="blocker", desc="引用缺失", status="open")
    ])
    issues = check("reviewer", p)
    assert any(i.code == "BLOCKER_OPEN" for i in issues)


def test_defender_gate_passes_with_ten_questions() -> None:
    p = _project()
    p.design.metrics = [Metric(id="MET1", name="m")]
    p.thesis.defense.questions = [
        DefenseQuestion(id=f"Q{i}", q=f"问题{i}", evidence_refs=["MET1"])
        for i in range(1, 11)
    ]
    assert check("defender", p) == []


def test_unknown_stage_raises() -> None:
    from gradswarm.core.errors import GateError
    import pytest
    with pytest.raises(GateError):
        check("nope", _project())
