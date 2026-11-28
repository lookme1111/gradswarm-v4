"""溯源闸门：论文正文里的每个事实/数字都必须能指回 project.json 里的真实产物。

论文轨只读 ``project.json``；本模块是交付前的硬闸门：
- ``{{claim:Cx}}`` 标记必须能解析到一条 claim；
- claim 的 evidence.ref 必须能在 design / thesis 各池中解析，且 kind 与前缀一致；
- 有数值的 metric claim 必须挂在一条真实 run 日志上，日志文件必须存在；
- chapter 文件必须存在，words 与正文一致；
- 正文里出现的、对得上 project 数值集合之外的定量数字，记为“凭空数字” blocker。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional

from gradswarm.core.schema import Project, resolve_evidence

try:  # A1 落地后由 core.gates 提供同一形状的 GateIssue
    from gradswarm.core.gates import GateIssue  # type: ignore
except ImportError:  # pragma: no cover - A1 尚未落地时的本地兜底
    from dataclasses import dataclass

    @dataclass
    class GateIssue:  # noqa: D401 - 与 core.gates.GateIssue 同字段
        stage: str
        code: str
        message: str
        severity: str = "blocker"


CLAIM_RE = re.compile(r"\{\{claim:(C\d+)\}\}")
# 定量数字：小数、百分比、带常见单位的整数（章节号/年份另作宽松处理）
NUM_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:%|MAE|RMSE|ms|s|分钟|小时|天|周|元|条|个|次|倍|步|样本|轮|折|dB|°C)?"
)
_HEADING_RE = re.compile(r"^\s*#+\s")
_ID_RE = re.compile(r"\b[A-Z]{1,4}\d+(?:-[A-Z]+)?\b")
_PLACEHOLDER_RE = re.compile(r"TODO-待填|待实测|待补充|待核验|____")

_PREFIX_KIND = {
    "MET": "metric",
    "RUN": "run",
    "EXP": "experiment",
    "ART": "artifact",
    "CT": "citation",
    "R": "requirement",
    "M": "module",
    "IF": "interface",
}


def _prefix(ref: str) -> str:
    return "".join(ch for ch in ref if ch.isalpha()).upper()


def chapter_body(chapter: Any, run_dir: Optional[Path]) -> str:
    """取一章正文：优先模型上的 ``body`` 附加字段，其次读 chapter.file。"""
    body = getattr(chapter, "body", None)
    if body:
        return body
    if chapter.file and run_dir is not None:
        f = run_dir / chapter.file
        if f.exists():
            return f.read_text(encoding="utf-8")
    return ""


def _text_numbers(blob: str, sink: set[str]) -> None:
    sink.update(n.strip() for n in NUM_RE.findall(blob or "") if n.strip())


def _known_numbers(project: Project) -> set[str]:
    """project 里允许出现在正文的数字集合（真实产物派生，不做四舍五入编造）。

    除指标值/耗时等结构化字段外，设计阶段各类自由文本（需求、方案、模块职责、
    接口契约、实验设置与结论、运行输出）中出现的数字也视为有来源；正文复述
    这些文本时不再判为凭空数字。
    """
    known: set[str] = set()
    for m in project.design.metrics:
        if m.value is not None:
            known.add(str(m.value))
            known.add(f"{m.value:g}")
        for field in (m.target, m.method, m.name):
            _text_numbers(field, known)
    for e in project.design.experiments:
        _text_numbers(e.setup, known)
        _text_numbers(e.conclusion or "", known)
    for r in project.design.runs:
        known.add(f"{r.duration_s:g}")
        if r.exit_code is not None:
            known.add(str(r.exit_code))
        _text_numbers(r.cmd, known)
        _text_numbers(r.stdout_tail, known)
    for c in project.thesis.citations:
        if c.year is not None:
            known.add(str(c.year))
    for req in project.requirements:
        _text_numbers(req.text, known)
    for mod in project.design.architecture.modules:
        _text_numbers(mod.responsibility, known)
    for iface in project.design.interfaces:
        _text_numbers(iface.contract, known)
    for a in project.design.survey.approaches:
        _text_numbers(a.summary, known)
        for bucket in (a.pros, a.cons):
            for item in bucket:
                _text_numbers(item, known)
    for g in project.design.survey.gaps:
        _text_numbers(g, known)
    _text_numbers(project.design.survey.conclusion, known)
    for obj in project.topic.objectives:
        _text_numbers(obj, known)
    known.add(str(project.topic.constraints.weeks))
    known.add(f"{project.topic.constraints.weeks:g}")
    known.add(str(project.topic.constraints.budget_cny))
    known.add(f"{project.topic.constraints.budget_cny:g}")
    for bucket in (project.topic.constraints.hardware, project.topic.constraints.software):
        for item in bucket:
            _text_numbers(item, known)
    return known


def check_traceability(project: Project, run_dir: Optional[Path] = None) -> list[GateIssue]:
    """返回溯源问题列表；空列表 = 0 error，闸门放行。"""
    issues: list[GateIssue] = []
    claims = {c.id: c for c in project.thesis.claims}
    known = _known_numbers(project)
    used_claims: set[str] = set()

    for chapter in project.thesis.chapters:
        body = chapter_body(chapter, run_dir)
        where = f"chapter {chapter.no} ({chapter.file or 'body'})"

        # ④ chapter 文件存在 + words 一致（words 校验不依赖文件是否落盘）
        if chapter.file:
            f = run_dir / chapter.file if run_dir else None
            if f is None or not f.exists():
                issues.append(GateIssue("writer", "chapter_file_missing",
                                         f"{where}: 文件不存在", "blocker"))
        if chapter.words:
            actual = _count_words(body)
            if actual != chapter.words:
                issues.append(GateIssue("writer", "words_mismatch",
                                        f"{where}: words={chapter.words} 与正文统计 {actual} 不一致",
                                        "major"))
        if not body:
            issues.append(GateIssue("writer", "chapter_body_empty", f"{where}: 正文为空", "blocker"))
            continue

        # ① 标记可解析
        for marker in CLAIM_RE.findall(body):
            used_claims.add(marker)
            if marker not in claims:
                issues.append(GateIssue("writer", "claim_not_found",
                                        f"{where}: {{{{claim:{marker}}}}} 未在 thesis.claims 中登记",
                                        "blocker"))

        # chapter.claims 列表自洽
        for cid in getattr(chapter, "claims", []) or []:
            if cid not in claims:
                issues.append(GateIssue("writer", "chapter_claim_unknown",
                                        f"{where}: 登记的 {cid} 不存在", "major"))

        # ⑤ 凭空数字：段落内定量数字既无 claim 标记，也不在 project 数值集合里
        for para in body.splitlines():
            if _HEADING_RE.match(para) or _PLACEHOLDER_RE.search(para):
                continue
            has_marker = bool(CLAIM_RE.search(para))
            # 章节序号（第 N 章 / 第 N 节 / 小节号）与产物编号不算定量声明
            scrubbed = re.sub(r"第\s*\d+\s*[章节]", "", para)
            scrubbed = re.sub(r"^\s*\d+(?:\.\d+)*\s*", "", scrubbed)
            scrubbed = _ID_RE.sub("", scrubbed)
            for tok in NUM_RE.findall(scrubbed):
                num = tok.strip()
                digits = re.match(r"\d+(?:\.\d+)?", num)
                digits = digits.group() if digits else num
                if not num or num in known or digits in known:
                    continue
                # 年份（四位）与纯章节序号宽松放行
                if re.fullmatch(r"(19|20)\d{2}", num):
                    continue
                if not has_marker:
                    issues.append(GateIssue("writer", "bare_number",
                                            f"{where}: 数字 {num} 找不到 project 来源，且段落无 claim 标记",
                                            "blocker"))

    # 摘要完整性：中文摘要为空或不足 200 字，记 major
    abstract_zh = project.thesis.abstract or ""
    if len(re.findall(r"[一-鿿]", abstract_zh)) < 200:
        issues.append(GateIssue(
            "writer", "abstract_too_short",
            "中文摘要为空或不足 200 字；请在 writer 阶段补齐背景、方法、结果与局限。",
            "major"))

    # ②③ claim 证据链
    for cid, claim in claims.items():
        obj, err = resolve_evidence(project, claim.evidence.ref)
        if err:
            issues.append(GateIssue("writer", "evidence_unresolved",
                                    f"{cid}: evidence.ref={claim.evidence.ref} 无法解析（{err}）",
                                    "blocker"))
            continue
        prefix = _prefix(claim.evidence.ref)
        expected = _PREFIX_KIND.get(prefix)
        if expected and claim.evidence.kind != expected:
            issues.append(GateIssue("writer", "evidence_kind_mismatch",
                                    f"{cid}: kind={claim.evidence.kind} 与 ref 前缀 {prefix}({expected}) 不符",
                                    "major"))
        # ③ metric 有数值时必须挂真实 run 日志，且日志文件在
        if prefix == "MET":
            metric = obj
            if metric.value is not None:
                ev = metric.evidence
                if ev is None or ev.kind not in ("run", "log", "dataset"):
                    issues.append(GateIssue("writer", "metric_missing_evidence",
                                            f"{cid}: {metric.id} 有数值但缺 run/log 证据", "blocker"))
                elif run_dir is not None:
                    run_obj, rerr = resolve_evidence(project, ev.ref)
                    log_path = getattr(run_obj, "log_path", "") if not rerr else ""
                    if log_path and not (run_dir / log_path).exists():
                        issues.append(GateIssue("writer", "metric_log_missing",
                                                f"{cid}: 证据日志 {log_path} 文件不存在", "major"))

    # 未被任何章节引用的 claim（minor，避免死证据）
    for cid in claims:
        if cid not in used_claims:
            issues.append(GateIssue("writer", "orphan_claim", f"{cid}: 未在任何正文中引用", "minor"))

    return issues


def _count_words(body: str) -> int:
    """本科论文字数：中文字符 + 连续 ASCII 词，与 writer 统计口径一致。"""
    cjk = len(re.findall(r"[一-鿿]", body))
    ascii_words = len(re.findall(r"[A-Za-z0-9]+", body))
    return cjk + ascii_words
