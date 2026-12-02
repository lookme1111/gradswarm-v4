"""论文轨 agent 离线测试：writer 三章 + reviewer 审稿 + defender 答辩问答。

先跑通设计轨（scope→runner）拿到真实 metrics/run 日志，再进论文轨；全程不联网。
"""
from __future__ import annotations

from gradswarm.agents.design.architect import ArchitectAgent
from gradswarm.agents.design.builder import BuilderAgent
from gradswarm.agents.design.runner import RunnerAgent
from gradswarm.agents.design.scope import ScopeAgent
from gradswarm.agents.design.survey import SurveyAgent
from gradswarm.agents.thesis import DefenderAgent, ReviewerAgent, WriterAgent
from gradswarm.core.schema import Claim, resolve_evidence


def run_design_chain(ctx):
    for agent in (ScopeAgent(), SurveyAgent(), ArchitectAgent(), BuilderAgent(), RunnerAgent()):
        result = agent.run(ctx)
        ctx.store.apply_patch(agent.stage, result.patch)
        ctx.store.add_artifacts(result.artifacts)
    return ctx


def test_writer_produces_three_traceable_chapters(ctx):
    run_design_chain(ctx)
    project = ctx.project

    result = WriterAgent().run(ctx)
    assert not result.issues, result.issues
    ctx.store.apply_patch("writer", result.patch)
    ctx.store.add_artifacts(result.artifacts)

    assert len(project.thesis.chapters) == 6
    for ch in project.thesis.chapters:
        assert ch.words >= 1000, f"第 {ch.no} 章字数 {ch.words}"
        assert len(ch.claims) >= 2, f"第 {ch.no} 章 claims 不足"
        assert (ctx.run_dir / ch.file).exists(), ch.file
        assert "{{claim:" in ch.body
        # 落盘人读副本不得残留裸标记
        disk = (ctx.run_dir / ch.file).read_text(encoding="utf-8")
        assert "{{claim" not in disk, ch.file
        # 禁用模板腔/宣传词
        for banned in ("首先", "其次", "最后", "综上所述", "赋能", "闭环", "抓手"):
            assert banned not in ch.body, f"第 {ch.no} 章出现禁用词 {banned}"

    # 摘要与关键词
    import re
    zh = len(re.findall(r"[一-鿿]", project.thesis.abstract))
    en_words = len(project.thesis.abstract_en.split())
    assert 200 <= zh <= 400, f"中文摘要 {zh} 字"
    assert 150 <= en_words <= 220, f"英文摘要 {en_words} 词"
    assert 1 <= len(project.thesis.keywords) <= 6  # 关键词只来自 topic.keywords，不编造

    for claim in project.thesis.claims:
        _, err = resolve_evidence(project, claim.evidence.ref)
        assert err == "", f"{claim.id}: {err}"

    # 第 5 章必须带出 runner 真实回填的指标值，不许另算
    ch5 = next(c for c in project.thesis.chapters if c.no == "5")
    real_metrics = [m for m in project.design.metrics if m.value is not None]
    assert real_metrics, "设计轨应已产出真实指标"
    for m in real_metrics:
        assert f"{m.value:g}" in ch5.body, f"正文缺少 {m.id} 实测值"

    # 文献已人工真实化：全部存在且经人工著录，标题不得为空
    for cite in project.thesis.citations:
        assert cite.exists is True
        assert cite.verified_by == "manual"
        assert cite.title.strip()


def test_reviewer_passes_clean_draft(ctx):
    run_design_chain(ctx)
    ctx.store.apply_patch("writer", WriterAgent().run(ctx).patch)

    result = ReviewerAgent().run(ctx)
    ctx.store.apply_patch("reviewer", result.patch)
    project = ctx.project

    blockers = [i for i in project.thesis.review.issues if i.severity == "blocker" and i.status == "open"]
    assert not blockers, [i.desc for i in blockers]
    assert project.thesis.review.rounds >= 1
    for ch in project.thesis.chapters:
        assert ch.status == "reviewed"


def test_reviewer_flags_bare_fabricated_number(ctx):
    run_design_chain(ctx)
    ctx.store.apply_patch("writer", WriterAgent().run(ctx).patch)
    project = ctx.project

    ch1 = project.thesis.chapters[0]
    ch1.body = ch1.body + "\n\n编造一句：模型精度达到 9.999，领先所有同类方法。"

    result = ReviewerAgent().run(ctx)
    descs = " ".join(i["desc"] for i in result.patch["thesis"]["review"]["issues"])
    assert "9.999" in descs


def test_defender_generates_resolvable_qa(ctx):
    run_design_chain(ctx)
    ctx.store.apply_patch("writer", WriterAgent().run(ctx).patch)
    ctx.store.apply_patch("reviewer", ReviewerAgent().run(ctx).patch)

    result = DefenderAgent().run(ctx)
    ctx.store.apply_patch("defender", result.patch)
    questions = ctx.project.thesis.defense.questions

    assert len(questions) >= 12
    categories = {q.category for q in questions}
    assert {"原理", "设计", "实验", "局限"} <= categories
    for q in questions:
        assert len(q.suggested_answer) >= 30
        assert q.evidence_refs, q.id
        for ref in q.evidence_refs:
            _, err = resolve_evidence(ctx.project, ref)
            assert err == "", f"{q.id} -> {ref}: {err}"
