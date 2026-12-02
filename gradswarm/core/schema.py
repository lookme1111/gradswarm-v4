"""Canonical data model for project.json —— 全平台唯一事实源。

This module is FROZEN by P0 (see ARCHITECTURE.md §2). Every agent writes into
exactly these field names; `extra="allow"` lets an agent stash optional
extras without breaking validation, but renaming a canonical field is a bug.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Model(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


# ---------------------------------------------------------------- topic / run
class Constraints(Model):
    weeks: int = 16
    budget_cny: float = 0
    hardware: list[str] = Field(default_factory=list)
    software: list[str] = Field(default_factory=list)


class TopicCfg(Model):
    id: str
    title: str
    title_en: str = ""
    degree: str = "本科"
    major: str = ""
    school_template: str = "generic"
    citation_style: str = "gbt7714"
    language: str = "zh"
    domain: str = ""  # 选题方向：web / ic / other（空 = 未分类的演示题）
    keywords: list[str] = Field(default_factory=list)
    background: str = ""
    problem: str = ""
    objectives: list[str] = Field(default_factory=list)
    constraints: Constraints = Field(default_factory=Constraints)
    data_sources: list[Any] = Field(default_factory=list)  # str 或 {synthetic/todo: 说明}
    evaluation: dict = Field(default_factory=dict)  # {primary_metric, secondary_metric, unit} 可选


class RunMeta(Model):
    id: str
    created_at: str = Field(default_factory=now_iso)
    mode: Literal["mock", "live"] = "mock"
    seed: int = 42
    profile: str = "mock"


# ---------------------------------------------------------------- requirements
class Requirement(Model):
    id: str
    text: str
    type: Literal["functional", "nonfunctional"] = "functional"
    priority: Literal["must", "should", "nice"] = "must"
    source: str = "user"
    status: Literal["confirmed", "assumed"] = "confirmed"


# ---------------------------------------------------------------- design track
class Risk(Model):
    id: str
    desc: str
    mitigation: str = ""


class Scope(Model):
    in_scope: list[str] = Field(default_factory=list)
    out_of_scope: list[str] = Field(default_factory=list)
    deliverables: list[str] = Field(default_factory=list)
    risks: list[Risk] = Field(default_factory=list)


class Approach(Model):
    id: str
    name: str
    summary: str = ""
    pros: list[str] = Field(default_factory=list)
    cons: list[str] = Field(default_factory=list)
    relevance: Literal["high", "mid", "low"] = "mid"
    citations: list[str] = Field(default_factory=list)


class Survey(Model):
    approaches: list[Approach] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    conclusion: str = ""


class InterfaceSpec(Model):
    id: str
    name: str
    kind: Literal["input", "output", "api"] = "api"
    contract: str = ""


class Module(Model):
    id: str
    name: str
    responsibility: str = ""
    depends_on: list[str] = Field(default_factory=list)
    interfaces: list[InterfaceSpec] = Field(default_factory=list)


class TechChoice(Model):
    layer: str
    choice: str
    reason: str = ""
    cost_cny: float = 0


class Milestone(Model):
    id: str
    week: int
    goal: str
    acceptance: str = ""


class Architecture(Model):
    modules: list[Module] = Field(default_factory=list)
    tech_stack: list[TechChoice] = Field(default_factory=list)
    milestones: list[Milestone] = Field(default_factory=list)
    data_flow: str = ""


class Iface(Model):
    id: str
    name: str
    producer: str
    consumer: str
    contract: str = ""


class Evidence(Model):
    kind: Literal["run", "log", "dataset", "metric", "experiment", "artifact", "citation",
                  "requirement", "module", "interface", "offline_sim", "offline_estimate"]
    ref: str
    sha256: Optional[str] = None


class Metric(Model):
    id: str
    name: str
    target: str = ""
    unit: str = ""
    method: str = ""
    value: Optional[float] = None
    measured_at: Optional[str] = None
    evidence: Optional[Evidence] = None


class Experiment(Model):
    id: str
    name: str
    setup: str = ""
    metrics: list[str] = Field(default_factory=list)
    run_ids: list[str] = Field(default_factory=list)
    status: Literal["planned", "done", "failed"] = "planned"
    conclusion: Optional[str] = None


class RunLog(Model):
    id: str
    experiment_id: str = ""
    cmd: str = ""
    exit_code: Optional[int] = None
    duration_s: float = 0
    log_path: str = ""
    stdout_tail: str = ""
    started_at: str = Field(default_factory=now_iso)


class Artifact(Model):
    id: str
    kind: Literal["code", "log", "chart", "doc", "dataset", "config", "screenshot"] = "code"
    path: str
    produced_by: str = ""
    sha256: str = ""
    bytes: int = 0
    created_at: str = Field(default_factory=now_iso)


class DesignTrack(Model):
    scope: Scope = Field(default_factory=Scope)
    survey: Survey = Field(default_factory=Survey)
    architecture: Architecture = Field(default_factory=Architecture)
    interfaces: list[Iface] = Field(default_factory=list)
    metrics: list[Metric] = Field(default_factory=list)
    experiments: list[Experiment] = Field(default_factory=list)
    runs: list[RunLog] = Field(default_factory=list)
    artifacts: list[Artifact] = Field(default_factory=list)


# ---------------------------------------------------------------- thesis track
class Section(Model):
    no: str
    title: str
    points: list[str] = Field(default_factory=list)


class OutlineItem(Model):
    no: str
    title: str
    sections: list[Section] = Field(default_factory=list)


class Claim(Model):
    id: str
    chapter: str = ""
    text: str
    evidence: Evidence
    verified: bool = False


class Chapter(Model):
    no: str
    title: str
    status: Literal["draft", "reviewed", "final"] = "draft"
    file: str = ""
    words: int = 0
    claims: list[str] = Field(default_factory=list)


class Citation(Model):
    id: str
    raw: str = ""
    title: str = ""
    authors: list[str] = Field(default_factory=list)
    venue: str = ""
    year: Optional[int] = None
    doi: str = ""
    url: str = ""
    exists: Optional[bool] = None
    verified_by: Literal["none", "crossref", "datacite", "manual"] = "none"
    checked_at: Optional[str] = None


class ReviewIssue(Model):
    id: str
    severity: Literal["blocker", "major", "minor"] = "minor"
    where: str = ""
    desc: str
    status: Literal["open", "fixed"] = "open"


class Review(Model):
    issues: list[ReviewIssue] = Field(default_factory=list)
    rounds: int = 0


class DefenseQuestion(Model):
    id: str
    q: str
    category: str = "原理"
    suggested_answer: str = ""
    evidence_refs: list[str] = Field(default_factory=list)


class Defense(Model):
    questions: list[DefenseQuestion] = Field(default_factory=list)


class ThesisTrack(Model):
    abstract: str = ""
    abstract_en: str = ""
    keywords: list[str] = Field(default_factory=list)
    outline: list[OutlineItem] = Field(default_factory=list)
    chapters: list[Chapter] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    review: Review = Field(default_factory=Review)
    defense: Defense = Field(default_factory=Defense)


# ---------------------------------------------------------------- meta
class GateState(Model):
    status: Literal["pending", "pass", "fail", "skip"] = "pending"
    issues: list[str] = Field(default_factory=list)
    rounds: int = 0


class HistoryEntry(Model):
    ts: str = Field(default_factory=now_iso)
    stage: str = ""
    action: str = ""
    note: str = ""


class Meta(Model):
    stage: str = "init"
    stages_done: list[str] = Field(default_factory=list)
    gates: dict[str, GateState] = Field(default_factory=dict)
    history: list[HistoryEntry] = Field(default_factory=list)


class Project(Model):
    schema_version: str = "1.0"
    run: RunMeta
    topic: TopicCfg
    requirements: list[Requirement] = Field(default_factory=list)
    design: DesignTrack = Field(default_factory=DesignTrack)
    thesis: ThesisTrack = Field(default_factory=ThesisTrack)
    meta: Meta = Field(default_factory=Meta)


# ---------------------------------------------------------------- lookup helpers
def find_by_id(items: list[Any], id_value: str) -> Any | None:
    for it in items:
        if getattr(it, "id", None) == id_value:
            return it
    return None


def resolve_evidence(project: Project, ref: str) -> tuple[Any | None, str]:
    """Resolve an evidence ref like MET1 / RUN2 / EXP1 / ART3 / CT4 / C5.

    Returns (obj, error). error is "" when resolved.
    """
    pools = {
        "MET": project.design.metrics,
        "RUN": project.design.runs,
        "EXP": project.design.experiments,
        "ART": project.design.artifacts,
        "CT": project.thesis.citations,
        "C": project.thesis.claims,
        "R": project.requirements,
        "M": project.design.architecture.modules,
        "IF": project.design.interfaces,
        "Q": project.thesis.defense.questions,
    }
    prefix = "".join(ch for ch in ref if ch.isalpha()).upper()
    pool = pools.get(prefix)
    if pool is None:
        return None, f"unknown evidence ref format: {ref}"
    obj = find_by_id(pool, ref)
    if obj is None:
        return None, f"evidence ref {ref} not found in {prefix} pool"
    return obj, ""
