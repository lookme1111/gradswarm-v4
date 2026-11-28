"""渲染层离线测试：md / 图表 / tex（xelatex 实测编译）/ docx 可读校验。"""
from __future__ import annotations

import shutil

import pytest
from docx import Document

from gradswarm.agents.thesis import DefenderAgent, ReviewerAgent, WriterAgent
from gradswarm.render.charts import render_charts
from gradswarm.render.docx import render_docx
from gradswarm.render.latex import compile_latex, render_latex
from gradswarm.render.markdown import render_markdown
from tests.test_thesis_writer import run_design_chain


def _prepared(ctx):
    run_design_chain(ctx)
    ctx.store.apply_patch("writer", WriterAgent().run(ctx).patch)
    ctx.store.apply_patch("reviewer", ReviewerAgent().run(ctx).patch)
    ctx.store.apply_patch("defender", DefenderAgent().run(ctx).patch)
    return ctx.project


def test_markdown_render(ctx):
    project = _prepared(ctx)
    md = render_markdown(project, ctx.run_dir)
    text = md.read_text(encoding="utf-8")
    assert "____待填" in text
    assert project.topic.title in text
    assert "〔见" in text and "｜" in text
    assert "参考文献" in text
    assert "证据溯源表" in text
    assert project.thesis.abstract[:20] in text
    assert "关键词" in text
    assert "{{claim" not in text


def test_charts_produce_two_figures(ctx):
    project = _prepared(ctx)
    figs = render_charts(project, ctx.run_dir)
    assert len(figs) >= 2
    for f in figs:
        assert f.exists()
        assert f.parent == ctx.run_dir  # 直写 out_dir 根下，不再自建 figures/ 子目录
    chart_arts = [a for a in project.design.artifacts if a.kind == "chart"]
    assert len(chart_arts) >= 2


@pytest.mark.skipif(shutil.which("xelatex") is None, reason="未安装 xelatex，跳过 PDF 编译实测")
def test_latex_compiles_with_xelatex(ctx):
    project = _prepared(ctx)
    render_charts(project, ctx.run_dir)
    tex = render_latex(project, ctx.run_dir)
    ok, tail = compile_latex(tex, ctx.run_dir)
    assert ok, tail
    assert (ctx.run_dir / "thesis.pdf").exists()


def test_docx_is_readable_with_tables(ctx):
    project = _prepared(ctx)
    render_charts(project, ctx.run_dir)
    docx_path = render_docx(project, ctx.run_dir)
    doc = Document(str(docx_path))
    assert len(doc.paragraphs) >= 10
    assert len(doc.tables) >= 1
