"""LaTeX 渲染：jinja2 套 generic 模板出 ``thesis.tex``，xelatex 编译。

优先 ctexart（本机已装 ctex + Noto CJK）；正文图路径相对 tex 文件。
``compile_latex`` 供自检调用，渲染本身只负责出 .tex。
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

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

_ESCAPE = {
    "\\": r"\textbackslash{}",
    "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
    "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_SECTION_RE = re.compile(r"^##\s+(\d+(?:\.\d+)?)\s+(.*)$")


def _escape(text: str) -> str:
    return "".join(_ESCAPE.get(ch, ch) for ch in text)


def _inline_tex(text: str) -> str:
    text = _escape(text)
    text = _BOLD_RE.sub(r"{\\bfseries \1}", text)
    return text


def _body_to_tex(body: str) -> list[dict]:
    """把 markdown 正文拆成小节；每节返回 {no,title,body_tex}。"""
    sections: list[dict] = []
    current: dict | None = None
    for raw in body.splitlines():
        m = _SECTION_RE.match(raw.strip())
        if m:
            current = {"no": m.group(1), "title": _inline_tex(m.group(2)), "lines": []}
            sections.append(current)
        else:
            if current is None:
                current = {"no": "", "title": "", "lines": []}
                sections.append(current)
            current["lines"].append(raw)
    out: list[dict] = []
    for sec in sections:
        paras = [p.strip() for p in "\n".join(sec["lines"]).split("\n\n") if p.strip()]
        body_tex = "\n\n".join(_inline_tex(p) for p in paras)
        out.append({"no": sec["no"], "title": sec["title"], "body_tex": body_tex})
    return out


def _stage_image(art: Any, project: Project, out_dir: Path) -> str:
    """定位图片并复制到 LaTeX 编译目录，返回纯文件名（不含空格/子目录）。"""
    out_dir = Path(out_dir)
    name = Path(art.path).name
    candidates = [
        out_dir / art.path,
        out_dir.parent / "figures" / name,
        out_dir / "figures" / name,
    ]
    located = next((c for c in candidates if c.exists()), None)
    if located is None:
        # 兜底：在运行目录下按文件名递归搜索
        for found in out_dir.rglob(name):
            located = found
            break
    if located is None:
        return name  # 让 xelatex 报错信息保持可读
    target = out_dir / name
    if located.resolve() != target.resolve():
        shutil.copy2(located, target)
    return name


def _has_ctex() -> bool:
    """检测本机是否装了 ctex；缺失时模板回退 article + fontspec/xeCJK。"""
    if not shutil.which("kpsewhich"):
        return False
    try:
        proc = subprocess.run(["kpsewhich", "ctex.sty"], capture_output=True,
                              text=True, timeout=10)
        return proc.returncode == 0 and bool(proc.stdout.strip())
    except (subprocess.SubprocessError, OSError):
        return False


def render_latex(project: Project, out_dir: Path, template_override: Path | None = None) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tpl_dir = Path(template_override) if template_override else template_dir(project)
    tpl_cfg = load_yaml(tpl_dir / "template.yaml")
    style = load_yaml(citation_style_path(project))
    cover = tpl_cfg.get("title_page", {})
    fmt = tpl_cfg.get("format", {})

    chapters = []
    for chapter in project.thesis.chapters:
        body = chapter_body(project, chapter, out_dir)
        body = replace_markers(body, project)
        chapters.append({
            "no": chapter.no,
            "title": _inline_tex(chapter.title),
            "sections": _body_to_tex(body),
        })

    figures = []
    for idx, art in enumerate(chart_entries(project, out_dir), start=1):
        rel = _stage_image(art, project, out_dir)
        figures.append({
            "path": rel,
            "caption": _inline_tex(figure_caption(art, idx)),
        })
    references = [
        {"id": cite.id, "text": _inline_tex(citation_text(
            cite, style, date.today().isoformat()))}
        for cite in project.thesis.citations
    ]

    keywords = project.thesis.keywords or project.topic.keywords
    env = Environment(loader=FileSystemLoader(str(tpl_dir)), trim_blocks=True, lstrip_blocks=True)
    template = env.get_template("thesis.tex.j2")
    tex = template.render(
        degree=_inline_tex(cover.get("degree", "____待填")),
        school=_inline_tex(cover.get("school", "____待填")),
        college=_inline_tex(cover.get("college", "____待填")),
        major=_inline_tex(cover.get("major", "____待填") or project.topic.major),
        title=_inline_tex(project.topic.title),
        title_en=_inline_tex(project.topic.title_en or "English Title to be Filled"),
        author=_inline_tex(cover.get("author", "____待填")),
        student_id=_inline_tex(cover.get("student_id", "____待填")),
        supervisor=_inline_tex(cover.get("supervisor", "____待填")),
        date=_inline_tex(cover.get("date", "____待填")),
        author_line="",
        abstract=_inline_tex(replace_markers(project.thesis.abstract or "____待填：摘要（280-400 字）。", project)),
        abstract_en=_inline_tex(replace_markers(project.thesis.abstract_en or "", project)),
        keywords=_inline_tex("、".join(keywords) or "____待填"),
        use_ctex=_has_ctex(),
        line_spacing=fmt.get("line_spacing", 1.5),
        chapters=chapters,
        figures=figures,
        references=references,
        trace_rows=trace_rows(project),
    )

    target = out_dir / "thesis.tex"
    target.write_text(tex, encoding="utf-8")
    return target


def compile_latex(tex_path: Path, out_dir: Path | None = None) -> tuple[bool, str]:
    """xelatex 实测编译；返回 (是否成功, 关键日志尾部)。"""
    tex_path = Path(tex_path)
    out_dir = Path(out_dir or tex_path.parent)
    proc = subprocess.run(
        ["xelatex", "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
        cwd=out_dir, capture_output=True, text=True, timeout=120,
    )
    log = (proc.stdout or "") + (proc.stderr or "")
    tail = "\n".join(log.splitlines()[-25:])
    ok = proc.returncode == 0 and (out_dir / "thesis.pdf").exists()
    return ok, tail
