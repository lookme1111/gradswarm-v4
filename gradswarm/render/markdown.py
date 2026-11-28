"""论文 Markdown 渲染：封面占位 + 中英文摘要 + 关键词 + 三章 + 图表 + 参考文献 + 溯源附录。

封面身份字段一律 ``____待填``，绝不编造。正文 ``{{claim:Cx}}`` 由
``replace_markers`` 换成“〔见 Cx｜REF〕”脚标，溯源表附在文末供逐条核对。
"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from gradswarm.core.schema import Project
from gradswarm.render.common import (
    chapter_body,
    citation_text,
    citation_style_path,
    load_yaml,
    replace_markers,
    resolve_image,
    template_dir,
    trace_rows,
    chart_entries,
    figure_caption,
)

_COVER_FIELDS = [
    ("学校", "school"),
    ("学院", "college"),
    ("专业", "major"),
    ("姓名", "author"),
    ("学号", "student_id"),
    ("指导教师", "supervisor"),
    ("日期", "date"),
]


def render_markdown(project: Project, out_dir: Path) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tpl = load_yaml(template_dir(project) / "template.yaml")
    style = load_yaml(citation_style_path(project))
    cover = tpl.get("title_page", {})
    topic = project.topic

    lines: list[str] = []
    lines.append(f"# {topic.title}")
    lines.append("")
    if topic.title_en:
        lines.append(f"**{topic.title_en}**")
        lines.append("")
    for label, key in _COVER_FIELDS:
        lines.append(f"- {label}：{cover.get(key) or '____待填'}")

    # 摘要（中文 + 英文）与关键词，排在正文之前
    lines.append("\n## 摘要\n")
    lines.append(replace_markers(project.thesis.abstract or "____待填：摘要（280-400 字）。", project))
    lines.append("")
    if project.thesis.abstract_en:
        lines.append("## Abstract\n")
        lines.append(replace_markers(project.thesis.abstract_en, project))
        lines.append("")
    keywords = project.thesis.keywords or topic.keywords
    lines.append(f"**关键词**：{'、'.join(keywords) if keywords else '____待填'}")
    lines.append("")

    for chapter in project.thesis.chapters:
        body = chapter_body(project, chapter, out_dir)
        lines.append(f"## {chapter.no} {chapter.title}")
        lines.append("")
        lines.append(replace_markers(body, project).rstrip())
        lines.append("")

    charts = chart_entries(project, out_dir)
    if charts:
        lines.append("## 图表清单\n")
        for idx, art in enumerate(charts, start=1):
            img = resolve_image(out_dir, art.path)
            href = os.path.relpath(img, out_dir).replace(os.sep, "/") if img else art.path
            lines.append(f"![{figure_caption(art, idx)}]({href})")
            lines.append(f"*{figure_caption(art, idx)}*")
        lines.append("")

    if project.thesis.citations:
        lines.append("## 参考文献\n")
        for cite in project.thesis.citations:
            lines.append(citation_text(cite, style, date.today().isoformat()))
        lines.append("")

    rows = trace_rows(project)
    if rows:
        lines.append("## 附录：证据溯源表\n")
        lines.append("| 编号 | 章节 | 证据指向 |")
        lines.append("| --- | --- | --- |")
        for row in rows:
            lines.append(f"| {row['claim']} | {row['chapter']} | {row['ref']} |")

    target = out_dir / "thesis.md"
    target.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return target
