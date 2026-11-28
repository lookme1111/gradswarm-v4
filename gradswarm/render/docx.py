"""python-docx 渲染：封面 + 摘要 + 三级标题 + 正文 + 嵌图 + 参考文献 + 指标表 + 溯源表。

排版参数读 ``templates/thesis/<school_template>/template.yaml``；不依赖 Word，
生成的 .docx 可直接打开打印。身份字段保持占位，不编造。
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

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

_SECTION_RE = re.compile(r"^##\s+(\d+(?:\.\d+)?)\s+(.*)$")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")


def _apply_run(run, font_name: str, size_pt: float, bold: bool = False) -> None:
    run.font.name = font_name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
    run.font.size = Pt(size_pt)
    run.font.bold = bold


def _add_paragraph(doc: Document, text: str, font_name: str, size: float,
                   bold: bool = False, align=None, line_spacing: float = 1.5) -> None:
    para = doc.add_paragraph()
    if align is not None:
        para.alignment = align
    para.paragraph_format.line_spacing = line_spacing
    text = _BOLD_RE.sub(r"\1", text)
    run = para.add_run(text)
    _apply_run(run, font_name, size, bold)


def render_docx(project: Project, out_dir: Path, template_override: Path | None = None) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tpl_dir = Path(template_override) if template_override else template_dir(project)
    cfg = load_yaml(tpl_dir / "template.yaml")
    style = load_yaml(citation_style_path(project))
    cover = cfg.get("title_page", {})
    fmt = cfg.get("format", {})
    page = fmt.get("page", {})

    font_name = fmt.get("body_font", "Noto Serif CJK SC")
    body_size = float(fmt.get("body_size_pt", 12))
    h1_size = float(fmt.get("heading", {}).get("h1_size_pt", 16))
    h2_size = float(fmt.get("heading", {}).get("h2_size_pt", 14))
    line_spacing = float(fmt.get("line_spacing", 1.5))
    margin = float(page.get("margin_cm", 2.5))

    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(margin)
        sec.bottom_margin = Cm(margin)
        sec.left_margin = Cm(margin)
        sec.right_margin = Cm(margin)
    normal = doc.styles["Normal"]
    normal.font.name = font_name
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
    normal.font.size = Pt(body_size)

    # ---- 封面 ----
    _add_paragraph(doc, project.topic.title, font_name, h1_size, bold=True)
    if project.topic.title_en:
        _add_paragraph(doc, project.topic.title_en, font_name, body_size)
    for label, key in [("学校", "school"), ("学院", "college"), ("专业", "major"),
                        ("姓名", "author"), ("学号", "student_id"),
                        ("指导教师", "supervisor"), ("日期", "date")]:
        value = cover.get(key) or "____待填"
        if key == "major" and not value:
            value = project.topic.major or "____待填"
        _add_paragraph(doc, f"{label}：{value}", font_name, body_size)

    # ---- 摘要（中文一段、英文一段）+ 关键词一行 ----
    doc.add_heading("摘要", level=1)
    _add_paragraph(doc, replace_markers(project.thesis.abstract or "____待填：摘要（280-400 字）。", project),
                   font_name, body_size, line_spacing=line_spacing)
    if project.thesis.abstract_en:
        doc.add_heading("Abstract", level=1)
        _add_paragraph(doc, replace_markers(project.thesis.abstract_en, project),
                       font_name, body_size, line_spacing=line_spacing)
    keywords = project.thesis.keywords or project.topic.keywords
    _add_paragraph(doc, f"关键词：{'、'.join(keywords) or '____待填'}",
                   font_name, body_size, bold=True)

    # ---- 正文 ----
    for chapter in project.thesis.chapters:
        body = replace_markers(chapter_body(project, chapter, out_dir), project)
        doc.add_heading(f"{chapter.no} {chapter.title}", level=1)
        current_para: list[str] = []
        for raw in body.splitlines():
            m = _SECTION_RE.match(raw.strip())
            if m:
                if current_para:
                    _add_paragraph(doc, "\n".join(current_para), font_name, body_size,
                                   line_spacing=line_spacing)
                    current_para = []
                doc.add_heading(f"{m.group(1)} {m.group(2)}", level=2)
            elif raw.strip():
                current_para.append(raw.strip())
        if current_para:
            _add_paragraph(doc, "\n".join(current_para), font_name, body_size,
                           line_spacing=line_spacing)

    # ---- 嵌图 ----
    for idx, art in enumerate(chart_entries(project, out_dir), start=1):
        img = resolve_image(out_dir, art.path)
        if img is not None:
            doc.add_picture(str(img), width=Cm(15))
            _add_paragraph(doc, figure_caption(art, idx),
                           font_name, body_size - 1, line_spacing=line_spacing)

    # ---- 参考文献 ----
    if project.thesis.citations:
        doc.add_heading("参考文献", level=1)
        for cite in project.thesis.citations:
            _add_paragraph(doc, citation_text(
                cite, style, date.today().isoformat()), font_name, body_size)

    # ---- 指标表 ----
    if project.design.metrics:
        doc.add_heading("实验指标", level=1)
        table = doc.add_table(rows=1, cols=5)
        table.style = "Table Grid"
        for i, head in enumerate(["编号", "指标", "目标", "实测值", "单位"]):
            table.rows[0].cells[i].text = head
        for metric in project.design.metrics:
            row = table.add_row().cells
            row[0].text = metric.id
            row[1].text = metric.name
            row[2].text = metric.target
            row[3].text = "待实测" if metric.value is None else f"{metric.value:g}"
            row[4].text = metric.unit

    # ---- 溯源表 ----
    rows = trace_rows(project)
    if rows:
        doc.add_heading("附录：证据溯源表", level=1)
        t = doc.add_table(rows=1, cols=3)
        t.style = "Table Grid"
        for i, head in enumerate(["编号", "章节", "证据指向"]):
            t.rows[0].cells[i].text = head
        for row in rows:
            cells = t.add_row().cells
            cells[0].text = row["claim"]
            cells[1].text = row["chapter"]
            cells[2].text = row["ref"]

    target = out_dir / "thesis.docx"
    doc.save(str(target))
    return target
