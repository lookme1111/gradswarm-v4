"""八道阶段闸门：每道闸门把 project.json 当前状态核对成 ``GateIssue`` 列表。

闸门只读 project（必要时读运行目录下的产物文件），不修改状态。
issue 的 message 必须写清"缺什么、怎么补"，让零基础用户能照着力。
"""
from __future__ import annotations

import hashlib
import py_compile
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from gradswarm.core.errors import GateError
from gradswarm.core.schema import Project, resolve_evidence


@dataclass(frozen=True)
class GateIssue:
    """一条未过闸门的问题。"""

    stage: str
    code: str
    message: str
    severity: str  # blocker | major | minor


# --------------------------------------------------------------------------- helpers
def _issue(stage: str, code: str, message: str, severity: str = "major") -> GateIssue:
    return GateIssue(stage=stage, code=code, message=message, severity=severity)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ----------------------------------------------------------------------------- scope
def _scope_gate(project: Project, root: Optional[Path] = None) -> list[GateIssue]:
    issues: list[GateIssue] = []
    reqs = project.requirements
    if len(reqs) < 3:
        issues.append(_issue(
            "scope", "REQ_COUNT",
            f"requirements 仅 {len(reqs)} 条，需 ≥3 条；请在 scope 阶段补齐功能/非功能需求（编号 R1、R2…）。",
        ))
    if reqs and not any(r.type == "functional" for r in reqs):
        issues.append(_issue(
            "scope", "REQ_FUNCTIONAL",
            "requirements 中没有 type=functional 的需求；请至少把一条核心需求标为 functional。",
        ))
    scope = project.design.scope
    if len(scope.in_scope) < 3:
        issues.append(_issue(
            "scope", "IN_SCOPE",
            f"scope.in_scope 仅 {len(scope.in_scope)} 条，需 ≥3 条；请列出本次设计明确要做的工作项。",
        ))
    if len(scope.deliverables) < 2:
        issues.append(_issue(
            "scope", "DELIVERABLES",
            f"scope.deliverables 仅 {len(scope.deliverables)} 项，需 ≥2 项；请写明要交付的系统/文档/脚本等产物。",
        ))
    if len(scope.risks) < 2:
        issues.append(_issue(
            "scope", "RISKS",
            f"scope.risks 仅 {len(scope.risks)} 条，需 ≥2 条；请为每条风险写明 desc 与 mitigation（缓解措施）。",
        ))
    return issues


# ---------------------------------------------------------------------------- survey
def _survey_gate(project: Project, root: Optional[Path] = None) -> list[GateIssue]:
    issues: list[GateIssue] = []
    survey = project.design.survey
    approaches = survey.approaches
    if len(approaches) < 3:
        issues.append(_issue(
            "survey", "APPROACH_COUNT",
            f"approaches 仅 {len(approaches)} 条，需 ≥3 条候选方案；请补充可选技术路线（编号 A1、A2…）。",
        ))
    high_mid = [a for a in approaches if a.relevance in ("high", "mid")]
    if len(high_mid) < 2:
        issues.append(_issue(
            "survey", "APPROACH_RELEVANCE",
            f"relevance 为 high/mid 的方案仅 {len(high_mid)} 条，需 ≥2 条；请重新评估各方案与题目的相关度。",
        ))
    if len(survey.gaps) < 2:
        issues.append(_issue(
            "survey", "GAPS",
            f"survey.gaps 仅 {len(survey.gaps)} 条，需 ≥2 条；请列出现有研究/方案尚未解决的空白点。",
        ))
    if not survey.conclusion.strip():
        issues.append(_issue(
            "survey", "CONCLUSION",
            "survey.conclusion 为空；请给出对候选方案的对比结论与倾向。",
        ))
    citation_map = {c.id: c for c in project.thesis.citations}
    for approach in approaches:
        for cid in approach.citations:
            citation = citation_map.get(cid)
            if citation is None:
                issues.append(_issue(
                    "survey", "CITATION_MISSING",
                    f"approach {approach.id} 引用的 {cid} 在 thesis.citations 中找不到；请先在 citations 登记该文献。",
                    "blocker",
                ))
            elif citation.exists is False:
                issues.append(_issue(
                    "survey", "CITATION_DEAD",
                    f"approach {approach.id} 引用的 {cid} 已核验不存在（exists=false）；请替换为真实可查的文献。",
                    "blocker",
                ))
    return issues


# ------------------------------------------------------------------------- architect
def _architect_gate(project: Project, root: Optional[Path] = None) -> list[GateIssue]:
    issues: list[GateIssue] = []
    arch = project.design.architecture
    modules = arch.modules
    if len(modules) < 4:
        issues.append(_issue(
            "architect", "MODULE_COUNT",
            f"modules 仅 {len(modules)} 个，需 ≥4 个；请拆分系统模块（编号 M1、M2…）并写明职责。",
        ))
    for module in modules:
        if len(module.interfaces) < 1:
            issues.append(_issue(
                "architect", "MODULE_INTERFACE",
                f"模块 {module.id}（{module.name}）没有任何 interface；请为每个模块定义至少一个输入/输出/接口契约。",
            ))
    if len(project.design.interfaces) < 3:
        issues.append(_issue(
            "architect", "INTERFACE_COUNT",
            f"design.interfaces 仅 {len(project.design.interfaces)} 条，需 ≥3 条；请补齐模块间接口（编号 IF1…）。",
        ))
    tech_stack = arch.tech_stack
    if len(tech_stack) < 2:
        issues.append(_issue(
            "architect", "TECH_STACK",
            f"tech_stack 仅 {len(tech_stack)} 项，需 ≥2 项；请列出各层选型（layer/choice）。",
        ))
    for choice in tech_stack:
        if not choice.reason.strip():
            issues.append(_issue(
                "architect", "TECH_REASON",
                f"技术选型 {choice.layer}/{choice.choice} 的 reason 为空；请写明选它的理由。",
            ))
    metrics = project.design.metrics
    if len(metrics) < 2:
        issues.append(_issue(
            "architect", "METRIC_COUNT",
            f"metrics 仅 {len(metrics)} 项，需 ≥2 项；请定义要评估的指标（编号 MET1…）。",
        ))
    for metric in metrics:
        for field in ("target", "unit", "method"):
            if not getattr(metric, field).strip():
                issues.append(_issue(
                    "architect", "METRIC_FIELD",
                    f"指标 {metric.id} 的 {field} 为空；请补齐 {field}（目标值/单位/测量方法）。",
                ))
    if len(arch.milestones) < 3:
        issues.append(_issue(
            "architect", "MILESTONES",
            f"milestones 仅 {len(arch.milestones)} 个，需 ≥3 个；请按周划分阶段目标与验收标准。",
        ))
    if len(project.design.experiments) < 1:
        issues.append(_issue(
            "architect", "EXPERIMENT",
            "experiments 为空；请至少规划一个对比实验（编号 EXP1…）。",
        ))
    return issues


# ---------------------------------------------------------------------------- builder
def _builder_gate(project: Project, root: Optional[Path] = None) -> list[GateIssue]:
    issues: list[GateIssue] = []
    code_arts = [a for a in project.design.artifacts if a.kind == "code"]
    if not code_arts:
        issues.append(_issue(
            "builder", "NO_CODE",
            "design.artifacts 中没有 kind=code 的产物；请在 builder 阶段至少产出一个可运行代码脚本。",
        ))
    for art in code_arts:
        file_path = Path(art.path)
        if root is not None and not file_path.is_absolute():
            file_path = root / file_path
        if not file_path.exists():
            issues.append(_issue(
                "builder", "CODE_MISSING",
                f"代码产物 {art.id}（{art.path}）文件不存在；请重新生成该脚本到 artifacts/code/ 下。",
                "blocker",
            ))
            continue
        actual_hash = _sha256_file(file_path)
        if art.sha256 and actual_hash != art.sha256:
            issues.append(_issue(
                "builder", "CODE_HASH",
                f"代码产物 {art.id} 的 sha256 不一致：记录 {art.sha256[:12]}…，实际 {actual_hash[:12]}…；请重新登记产物哈希。",
                "blocker",
            ))
        # 仅对 Python 源码做 py_compile；HTML/Verilog 等其它语言只校验存在性与哈希。
        if file_path.suffix == ".py":
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    py_compile.compile(
                        str(file_path),
                        cfile=str(Path(tmp) / f"{art.id}.pyc"),
                        doraise=True,
                    )
            except py_compile.PyCompileError as exc:
                issues.append(_issue(
                    "builder", "CODE_COMPILE",
                    f"代码产物 {art.id} 无法通过 py_compile：{str(exc)[:200]}；请修复语法错误后重新生成。",
                    "blocker",
                ))
    return issues


# ----------------------------------------------------------------------------- runner
def _runner_gate(project: Project, root: Optional[Path] = None) -> list[GateIssue]:
    issues: list[GateIssue] = []
    run_map = {run.id: run for run in project.design.runs}
    for metric in project.design.metrics:
        if metric.value is not None:
            evidence = metric.evidence
            if evidence is None or evidence.kind != "run":
                issues.append(_issue(
                    "runner", "METRIC_EVIDENCE",
                    f"指标 {metric.id} 已有数值，但 evidence 不是 run 类型；请把它挂到真实执行记录（evidence.kind=run）。",
                    "blocker",
                ))
            else:
                run = run_map.get(evidence.ref)
                if run is None:
                    issues.append(_issue(
                        "runner", "RUN_MISSING",
                        f"指标 {metric.id} 的 evidence.ref={evidence.ref} 找不到对应 run；请核对 RUN 编号。",
                        "blocker",
                    ))
                elif run.exit_code != 0:
                    issues.append(_issue(
                        "runner", "RUN_FAILED",
                        f"指标 {metric.id} 来自 run {evidence.ref}（exit_code={run.exit_code}），执行未成功；请重跑实验并更新数值。",
                        "blocker",
                    ))
        elif "TODO-待填" not in metric.method:
            issues.append(_issue(
                "runner", "METRIC_PENDING",
                f"指标 {metric.id} 暂无数值，且 method 未标注 TODO-待填；请补实验数据，或在 method 里写 TODO-待填 占位。",
            ))
    experiments = project.design.experiments
    if len(experiments) < 1:
        issues.append(_issue(
            "runner", "NO_EXPERIMENT",
            "experiments 为空；请至少完成一个实验并留下 run 记录。",
        ))
    for experiment in experiments:
        if experiment.status not in ("done", "failed"):
            issues.append(_issue(
                "runner", "EXP_STATUS",
                f"实验 {experiment.id} 状态为 {experiment.status}；请执行后标为 done 或 failed。",
            ))
        if not (experiment.conclusion or "").strip():
            issues.append(_issue(
                "runner", "EXP_CONCLUSION",
                f"实验 {experiment.id} 缺少 conclusion；请根据执行结果填写结论。",
            ))
    return issues


# ----------------------------------------------------------------------------- writer
def _writer_gate(project: Project, root: Optional[Path] = None) -> list[GateIssue]:
    issues: list[GateIssue] = []
    chapters = {ch.no: ch for ch in project.thesis.chapters}
    expected = ("1", "2", "3")
    missing = [no for no in expected if no not in chapters]
    extra = [ch.no for ch in project.thesis.chapters if ch.no not in expected]
    if missing:
        issues.append(_issue(
            "writer", "CHAPTER_MISSING",
            f"论文章节缺：{', '.join(missing)}；请在 writer 阶段补齐第 1、2、3 章，三章缺一不可。",
            "blocker",
        ))
    if extra:
        issues.append(_issue(
            "writer", "CHAPTER_EXTRA",
            f"出现了第 {', '.join(extra)} 章；本阶段只允许产出 1/2/3 章，请删除多余章节。",
        ))
    for chapter in project.thesis.chapters:
        if root is not None and chapter.file:
            file_path = Path(chapter.file)
            if not file_path.is_absolute():
                file_path = root / file_path
            if not file_path.exists():
                issues.append(_issue(
                    "writer", "CHAPTER_FILE",
                    f"第 {chapter.no} 章文件 {chapter.file} 不存在；请重新渲染该章节。",
                    "blocker",
                ))
        if chapter.words < 800:
            issues.append(_issue(
                "writer", "CHAPTER_WORDS",
                f"第 {chapter.no} 章仅 {chapter.words} 字，需 ≥800 字；请扩充正文内容。",
            ))
        if len(chapter.claims) < 2:
            issues.append(_issue(
                "writer", "CHAPTER_CLAIMS",
                f"第 {chapter.no} 章仅 {len(chapter.claims)} 条 claim，需 ≥2 条；请为关键论点挂可追溯证据。",
            ))
        for claim_id in chapter.claims:
            claim, err = resolve_evidence(project, claim_id)
            if err:
                issues.append(_issue(
                    "writer", "CLAIM_TRACE",
                    f"第 {chapter.no} 章 claim {claim_id} 无法解析：{err}；请核对 claim 编号。",
                    "blocker",
                ))
                continue
            evidence = getattr(claim, "evidence", None)
            if evidence is not None:
                _, ev_err = resolve_evidence(project, evidence.ref)
                if ev_err:
                    issues.append(_issue(
                        "writer", "CLAIM_EVIDENCE",
                        f"第 {chapter.no} 章 claim {claim_id} 的证据 {evidence.ref} 无法解析：{ev_err}；"
                        "请核对 evidence.ref 指向的 MET/EXP/RUN/ART 编号。",
                        "blocker",
                    ))
    return issues


# --------------------------------------------------------------------------- reviewer
def _reviewer_gate(project: Project, root: Optional[Path] = None) -> list[GateIssue]:
    issues: list[GateIssue] = []
    for issue in project.thesis.review.issues:
        if issue.severity == "blocker" and issue.status == "open":
            issues.append(_issue(
                "reviewer", "BLOCKER_OPEN",
                f"存在未解决的 blocker：{issue.id}（{issue.where}）{issue.desc}；请修复后重新 review。",
                "blocker",
            ))
    return issues


# --------------------------------------------------------------------------- defender
def _defender_gate(project: Project, root: Optional[Path] = None) -> list[GateIssue]:
    issues: list[GateIssue] = []
    questions = project.thesis.defense.questions
    if len(questions) < 10:
        issues.append(_issue(
            "defender", "QUESTION_COUNT",
            f"答辩问题仅 {len(questions)} 条，需 ≥10 条；请补齐原理/方案/风险类问答（编号 Q1…）。",
        ))
    for question in questions:
        if len(question.evidence_refs) < 1:
            issues.append(_issue(
                "defender", "QUESTION_REF",
                f"问题 {question.id} 没有 evidence_refs；请至少挂一条可追溯证据（MET/EXP/RUN/ART…）。",
                "blocker",
            ))
        for ref in question.evidence_refs:
            _, err = resolve_evidence(project, ref)
            if err:
                issues.append(_issue(
                    "defender", "QUESTION_TRACE",
                    f"问题 {question.id} 的证据 {ref} 无法解析：{err}；请核对引用编号。",
                    "blocker",
                ))
    return issues


# --------------------------------------------------------------------------- registry
GATES: dict[str, Callable[[Project], list[GateIssue]]] = {
    "scope": _scope_gate,
    "survey": _survey_gate,
    "architect": _architect_gate,
    "builder": _builder_gate,
    "runner": _runner_gate,
    "writer": _writer_gate,
    "reviewer": _reviewer_gate,
    "defender": _defender_gate,
}


def check(stage: str, project: Project, root: Optional[Path] = None) -> list[GateIssue]:
    """执行某 stage 的闸门；未知 stage 抛 ``GateError``。"""
    gate = GATES.get(stage)
    if gate is None:
        raise GateError(f"未知 stage '{stage}'；已注册闸门：{sorted(GATES.keys())}。")
    return gate(project, root)
