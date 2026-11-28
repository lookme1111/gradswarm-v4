"""溯源闸门与引用核验离线测试。不联网；负面用例手工构造。"""
from __future__ import annotations

from gradswarm.agents.thesis import WriterAgent
from gradswarm.core.schema import Claim, Evidence
from gradswarm.verify.citations import verify_citations
from gradswarm.verify.traceability import check_traceability
from tests.test_thesis_writer import run_design_chain


def _writer_project(ctx):
    run_design_chain(ctx)
    ctx.store.apply_patch("writer", WriterAgent().run(ctx).patch)
    return ctx.project


def test_clean_project_has_no_blocker(ctx):
    from gradswarm.agents.thesis import WriterAgent
    project = _writer_project(ctx)
    issues = check_traceability(project, ctx.run_dir)
    blockers = [i for i in issues if i.severity == "blocker"]
    assert not blockers, [(i.code, i.message) for i in blockers]


def test_unresolved_evidence_is_blocker(ctx):
    from gradswarm.agents.thesis import WriterAgent
    project = _writer_project(ctx)
    project.thesis.claims.append(Claim(
        id="C99", chapter="3", text="悬空证据",
        evidence=Evidence(kind="metric", ref="MET99"),
    ))
    issues = check_traceability(project, ctx.run_dir)
    assert any(i.code == "evidence_unresolved" for i in issues)


def test_metric_value_without_run_evidence_is_blocker(ctx):
    from gradswarm.agents.thesis import WriterAgent
    project = _writer_project(ctx)
    metric = project.design.metrics[0]
    metric.evidence = None
    issues = check_traceability(project, ctx.run_dir)
    assert any(i.code == "metric_missing_evidence" for i in issues)


def test_missing_chapter_file_and_words_mismatch(ctx):
    from gradswarm.agents.thesis import WriterAgent
    project = _writer_project(ctx)
    ch1 = project.thesis.chapters[0]
    ch1.file = "thesis/no-such-chapter.md"
    ch1.words = 99999
    issues = check_traceability(project, ctx.run_dir)
    codes = {i.code for i in issues}
    assert "chapter_file_missing" in codes
    assert "words_mismatch" in codes


def test_bare_number_without_claim_is_blocker(ctx):
    from gradswarm.agents.thesis import WriterAgent
    project = _writer_project(ctx)
    ch1 = project.thesis.chapters[0]
    ch1.body = ch1.body + "\n\n这一段没有任何证据标记，却写着误差 8.88。"
    issues = check_traceability(project, ctx.run_dir)
    bare = [i for i in issues if i.code == "bare_number"]
    assert bare and any("8.88" in i.message for i in bare)


def test_short_abstract_is_major(ctx):
    project = _writer_project(ctx)
    project.thesis.abstract = "摘要过短。"
    issues = check_traceability(project, ctx.run_dir)
    short = [i for i in issues if i.code == "abstract_too_short"]
    assert short and short[0].severity == "major"


def test_root_url_detected_as_non_item():
    from gradswarm.verify.citations import _is_root_url
    assert _is_root_url("https://openstd.samr.gov.cn/")
    assert _is_root_url("https://openstd.samr.gov.cn/")
    assert _is_root_url("https://docs.python.org")
    assert not _is_root_url("https://peps.python.org/pep-0008/")


def test_citations_offline_stay_unverified(ctx):
    project = ctx.project
    from gradswarm.core.schema import Citation
    project.thesis.citations.append(Citation(id="CT9", title="某篇待核验文献", doi="", url=""))
    result = verify_citations(project, network=False)
    assert result["checked"] >= 1
    assert "CT9" in result["unverified"]
    ct9 = next(c for c in project.thesis.citations if c.id == "CT9")
    assert ct9.exists is None
    assert ct9.verified_by == "none"
