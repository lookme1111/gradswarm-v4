"""质量评审引擎：把 project.json 对照 config/quality.yaml 的合格标准，产出结构化问题。

与 core/gates.py 的区别：
- gates 是"阶段闸门"，负责阶段流转的最低校验且部分逻辑写死；
- quality 是"合格评审"，按可配置的学位标准做高标准、可解释的审计，
  每条 Finding 都带可执行的修复指令，供 autopilot 反馈给对应 agent 自动返工。

本模块只读 project，不修改任何状态，也不依赖网络。
"""
from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import yaml

from gradswarm.core.config import ROOT
from gradswarm.core.schema import Project

QUALITY_PATH = ROOT / "config" / "quality.yaml"

#: 缺省合格标准（quality.yaml 缺失或字段不全时兜底，保证评审永远可运行）
_DEFAULTS: dict[str, Any] = {
    "autopilot": {"max_rounds": 4, "fail_on_exhaust": True, "final_audit": True},
    "thesis": {
        "chapter_count": 6,
        "min_words_per_chapter": 1000,
        "min_total_words": 8000,
        "min_claims_per_chapter": 2,
        "min_abstract_cjk": 220,
        "require_english_abstract": True,
        "citations": {
            "min_total": 12, "min_english": 3,
            "min_recent_5_years": 4, "require_diverse_types": True,
        },
        "figures": {"min_total": 5},
    },
    "design": {
        "min_requirements": 5, "min_functional": 3, "min_approaches": 3,
        "min_modules": 4, "min_interfaces": 3, "min_metrics": 2,
        "min_experiments": 1, "require_code": True, "require_successful_run": True,
    },
}


@dataclass(frozen=True)
class Finding:
    """一条不合格项；message 同时是给 agent 的修复指令。"""

    code: str
    severity: str  # blocker | major | minor
    where: str
    message: str


# --------------------------------------------------------------------------- #
# 加载与工具
# --------------------------------------------------------------------------- #
def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_quality(path: Path = QUALITY_PATH) -> dict[str, Any]:
    """加载合格标准，缺字段用默认值补齐。"""
    data: dict[str, Any] = {}
    if path.exists():
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return _deep_merge(_DEFAULTS, data if isinstance(data, dict) else {})


def _cjk(text: str) -> int:
    return len(re.findall(r"[一-鿿]", text or ""))


def _is_english(citation: Any) -> bool:
    """标题/原始著录以 ASCII 为主即视为英文文献。"""
    text = " ".join(filter(None, [
        getattr(citation, "title", ""), getattr(citation, "raw", ""), getattr(citation, "venue", ""),
    ]))
    if not text.strip():
        return False
    return _cjk(text) < max(1, len(text) * 0.2)


def _doc_type(citation: Any) -> str:
    """从 GB/T 7714 著录（[J]/[M]/[S]/[C]/[D]）识别文献类型。"""
    raw = getattr(citation, "raw", "") or ""
    m = re.search(r"\[([JMSCDNPR])\]", raw)
    return m.group(1) if m else "?"


# --------------------------------------------------------------------------- #
# 分块评审
# --------------------------------------------------------------------------- #
def _audit_design(project: Project, q: dict, stage: Optional[str] = None) -> list[Finding]:
    """设计轨评审。

    按阶段只检查该阶段 agent 能产出的项，rework 指令才可能被对应 agent 执行：
    scope=需求；survey=候选方案；architect=模块/接口/指标/实验；
    builder=代码产物；runner=成功执行记录。stage=None 时整体全量检查。
    """
    d = q["design"]
    out: list[Finding] = []
    design = project.design

    def check_requirements() -> list[Finding]:
        r: list[Finding] = []
        reqs = project.requirements
        if len(reqs) < d["min_requirements"]:
            r.append(Finding("REQ_COUNT", "major", "requirements",
                             f"需求仅 {len(reqs)} 条，需 ≥{d['min_requirements']} 条；请补功能/非功能需求（R1、R2…）。"))
        functional = [x for x in reqs if x.type == "functional"]
        if len(functional) < d["min_functional"]:
            r.append(Finding("REQ_FUNCTIONAL", "major", "requirements",
                             f"功能需求仅 {len(functional)} 条，需 ≥{d['min_functional']} 条；请把核心业务标为 functional。"))
        return r

    def check_approaches() -> list[Finding]:
        approaches = design.survey.approaches
        if len(approaches) < d["min_approaches"]:
            return [Finding("APPROACH_COUNT", "major", "survey",
                            f"候选方案仅 {len(approaches)} 条，需 ≥{d['min_approaches']} 条；请补技术路线（A1、A2…）。")]
        return []

    def check_architecture() -> list[Finding]:
        r: list[Finding] = []
        modules = design.architecture.modules
        if len(modules) < d["min_modules"]:
            r.append(Finding("MODULE_COUNT", "major", "architecture",
                             f"模块仅 {len(modules)} 个，需 ≥{d['min_modules']} 个；请拆分模块并写明职责（M1、M2…）。"))
        if len(design.interfaces) < d["min_interfaces"]:
            r.append(Finding("INTERFACE_COUNT", "major", "interfaces",
                             f"接口仅 {len(design.interfaces)} 条，需 ≥{d['min_interfaces']} 条；请补模块间接口契约（IF1…）。"))
        if len(design.metrics) < d["min_metrics"]:
            r.append(Finding("METRIC_COUNT", "major", "metrics",
                             f"指标仅 {len(design.metrics)} 项，需 ≥{d['min_metrics']} 项；请定义可测指标（MET1…）。"))
        if len(design.experiments) < d["min_experiments"]:
            r.append(Finding("EXPERIMENT_COUNT", "major", "experiments",
                             f"实验仅 {len(design.experiments)} 个，需 ≥{d['min_experiments']} 个；请规划对比实验（EXP1…）。"))
        return r

    def check_code() -> list[Finding]:
        code_arts = [a for a in design.artifacts if a.kind == "code"]
        if d["require_code"] and not code_arts:
            return [Finding("NO_CODE", "blocker", "artifacts",
                            "没有任何代码产物；请生成可运行工程并登记为 kind=code。")]
        return []

    def check_run() -> list[Finding]:
        if d["require_successful_run"]:
            ok_runs = [r for r in design.runs if r.exit_code == 0]
            if not ok_runs:
                return [Finding("NO_SUCCESS_RUN", "blocker", "runs",
                                "没有退出码为 0 的真实执行记录；请修复工程后重新运行直到成功。")]
        return []

    groups: dict[str, list] = {
        "scope": [check_requirements],
        "survey": [check_approaches],
        "architect": [check_architecture],
        "builder": [check_code],
        "runner": [check_run],
    }
    if stage is None:
        funcs = [check_requirements, check_approaches, check_architecture,
                 check_code, check_run]
    else:
        funcs = groups.get(stage, [])
    for fn in funcs:
        out.extend(fn())
    return out


def _audit_thesis(project: Project, q: dict) -> list[Finding]:
    t = q["thesis"]
    out: list[Finding] = []
    thesis = project.thesis
    chapters = thesis.chapters

    # 章节数
    if len(chapters) < t["chapter_count"]:
        out.append(Finding("CHAPTER_COUNT", "blocker", "thesis.chapters",
                           f"章节仅 {len(chapters)} 章，需 {t['chapter_count']} 章；请补齐第 "
                           f"{len(chapters) + 1}–{t['chapter_count']} 章。"))

    total_words = 0
    for ch in chapters:
        total_words += int(ch.words or 0)
        if ch.words < t["min_words_per_chapter"]:
            out.append(Finding("CHAPTER_WORDS", "major", f"chapter {ch.no}",
                               f"第 {ch.no} 章仅 {ch.words} 字，需 ≥{t['min_words_per_chapter']} 字；请扩充实质内容。"))
        if len(ch.claims) < t["min_claims_per_chapter"]:
            out.append(Finding("CHAPTER_CLAIMS", "major", f"chapter {ch.no}",
                               f"第 {ch.no} 章 claim 仅 {len(ch.claims)} 条，需 "
                               f"≥{t['min_claims_per_chapter']} 条；请为关键论点挂可追溯证据。"))

    if total_words < t["min_total_words"]:
        out.append(Finding("TOTAL_WORDS", "blocker", "thesis",
                           f"全文仅 {total_words} 字，需 ≥{t['min_total_words']} 字；请在各章扩充内容。"))

    # 摘要
    if _cjk(thesis.abstract) < t["min_abstract_cjk"]:
        out.append(Finding("ABSTRACT_SHORT", "major", "thesis.abstract",
                           f"中文摘要仅 {_cjk(thesis.abstract)} 字，需 ≥{t['min_abstract_cjk']} 字；"
                           "请补背景、方法、结果与局限。"))
    if t["require_english_abstract"] and not (thesis.abstract_en or "").strip():
        out.append(Finding("ABSTRACT_EN_MISSING", "major", "thesis.abstract_en",
                           "缺少英文摘要；请补与中文摘要对应的 Abstract。"))

    # 文献
    cq = t["citations"]
    citations = thesis.citations
    if len(citations) < cq["min_total"]:
        out.append(Finding("CITATION_COUNT", "blocker", "thesis.citations",
                           f"参考文献仅 {len(citations)} 篇，需 ≥{cq['min_total']} 篇；"
                           "请检索真实文献补全（可使用 literature 命令）。"))
    english = [c for c in citations if _is_english(c)]
    if len(english) < cq["min_english"]:
        out.append(Finding("CITATION_ENGLISH", "major", "thesis.citations",
                           f"英文文献仅 {len(english)} 篇，需 ≥{cq['min_english']} 篇；请补英文期刊/会议文献。"))

    cutoff = datetime.datetime.now().year - 4
    recent = [c for c in citations if (c.year or 0) >= cutoff]
    if len(recent) < cq["min_recent_5_years"]:
        out.append(Finding("CITATION_RECENT", "major", "thesis.citations",
                           f"近 5 年（{cutoff} 年以来）文献仅 {len(recent)} 篇，需 "
                           f"≥{cq['min_recent_5_years']} 篇；请补近年文献。"))

    if cq["require_diverse_types"]:
        types = {_doc_type(c) for c in citations}
        if len(types) < 3:
            out.append(Finding("CITATION_TYPES", "minor", "thesis.citations",
                               f"文献类型仅 {sorted(types)}，需 ≥3 类；请在期刊[J]、专著[M]、标准[S]、"
                               "会议[C]、学位论文[D] 中搭配。"))

    # 图表
    figs = [a for a in design_figures(project)]
    if len(figs) < t["figures"]["min_total"]:
        out.append(Finding("FIGURE_COUNT", "major", "artifacts",
                           f"图表/截图仅 {len(figs)} 张，需 ≥{t['figures']['min_total']} 张；"
                           "请补架构图、流程图、实验图或运行截图。"))
    return out


def design_figures(project: Project) -> list[Any]:
    """收集图表类产物：截图、图表，以及 doc 类配图。"""
    return [a for a in project.design.artifacts
            if a.kind in ("screenshot", "chart")]


# --------------------------------------------------------------------------- #
# 对外入口
# --------------------------------------------------------------------------- #
#: 阶段 → 该阶段相关的评审块
_STAGE_BLOCKS = {
    "scope": ("design",), "survey": ("design",), "architect": ("design",),
    "builder": ("design",), "runner": ("design",),
    "writer": ("thesis",), "reviewer": ("thesis",), "defender": ("thesis",),
}


def audit(project: Project, *, stage: Optional[str] = None,
          quality: Optional[dict] = None) -> list[Finding]:
    """对 project 做合格评审。

    stage 给定时只评审该阶段相关块（用于阶段内闭环）；
    stage=None 时做整体最终审计（设计 + 论文全部标准）。
    """
    q = quality or load_quality()
    blocks = ("design", "thesis") if stage is None else _STAGE_BLOCKS.get(stage, ("design", "thesis"))
    findings: list[Finding] = []
    if "design" in blocks:
        findings.extend(_audit_design(project, q, stage))
    if "thesis" in blocks:
        findings.extend(_audit_thesis(project, q))
    return findings


def blockers(findings: list[Finding]) -> list[Finding]:
    return [f for f in findings if f.severity == "blocker"]


def to_rework_messages(findings: list[Finding]) -> list[str]:
    """把 Finding 转成可塞进 rework_issues 的修复指令文本。"""
    return [f"[{f.code}] {f.message}" for f in findings]
