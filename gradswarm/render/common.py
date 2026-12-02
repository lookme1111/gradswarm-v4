"""渲染层共享工具：模板/引用样式读取、claim 标记替换、溯源行、题录拼装。"""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import yaml

from gradswarm.core.schema import Project, resolve_evidence

CLAIM_RE = re.compile(r"\{\{claim:(C\d+)\}\}")


ROOT = Path(__file__).resolve().parents[2]


def template_dir(project: Project) -> Path:
    name = getattr(project.topic, "school_template", "generic") or "generic"
    d = ROOT / "templates" / "thesis" / name
    return d if d.exists() else ROOT / "templates" / "thesis" / "generic"


def citation_style_path(project: Project) -> Path:
    name = getattr(project.topic, "citation_style", "gbt7714") or "gbt7714"
    return ROOT / "templates" / "citations" / f"{name}.yaml"


def load_yaml(path: str | Path) -> dict:
    p = Path(path)
    if not p.exists():
        return {}
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def claim_map(project: Project) -> dict[str, Any]:
    return {c.id: c for c in project.thesis.claims}


def replace_markers(text: str, project: Project) -> str:
    """``{{claim:C1}}`` → ``〔见 C1｜MET1〕``（claim 号 + 证据号，唯一脚标）。

    解析不到时保留原标记，供溯源闸门报错。
    """
    claims = claim_map(project)

    def _sub(m: re.Match) -> str:
        cid = m.group(1)
        claim = claims.get(cid)
        if claim is None:
            return m.group(0)
        return f"〔见 {cid}｜{claim.evidence.ref}〕"

    return CLAIM_RE.sub(_sub, text)


def chapter_body(project: Project, chapter: Any, run_dir: Path | None) -> str:
    body = getattr(chapter, "body", None)
    if body:
        return body
    if chapter.file and run_dir is not None:
        f = run_dir / chapter.file
        if f.exists():
            return f.read_text(encoding="utf-8")
    return ""


def resolve_image(out_dir: Path, rel_path: str) -> Path | None:
    """按产物路径找图片：先渲染目录，再回退同级 figures/ 目录。"""
    candidates = [Path(out_dir) / rel_path, Path(out_dir).parent / "figures" / rel_path]
    for c in candidates:
        if c.exists():
            return c
    return None


def unique_chart_artifacts(project: Project) -> list[Any]:
    """同一路径只保留一条可嵌图登记（chart 或 screenshot），重复导出的旧条目不重复嵌图。"""
    seen: set[str] = set()
    out: list[Any] = []
    for art in project.design.artifacts:
        if art.kind not in ("chart", "screenshot") or art.path in seen:
            continue
        seen.add(art.path)
        out.append(art)
    return out


def chart_entries(project: Project, out_dir: Path) -> list[Any]:
    """待嵌图表清单：基础图表（metrics/run/chapter）始终确保生成，再并入 runner 采集的
    运行截图，最后兜底扫描 figures 目录，保证截图存在时也不会漏掉基础图表。"""
    fig_dir = Path(out_dir).parent / "figures"
    from gradswarm.render.charts import render_charts

    render_charts(project, fig_dir)  # 幂等：同名 chart 先移除再登记，不会重复
    arts = unique_chart_artifacts(project)
    if fig_dir.exists():
        registered = {a.path for a in arts}
        for png in sorted(fig_dir.glob("*.png")):
            if png.name not in registered:
                arts.append(SimpleNamespace(kind="chart", path=png.name, id=""))
    return arts


# 图题：按图片文件名映射中文学名；ART 编号只出现在溯源表，不进图注。
FIGURE_TITLES = {
    "metrics_target_vs_actual.png": "指标目标值与实测值对比",
    "run_duration.png": "运行耗时",
    "chapter_words.png": "章节篇幅",
    "screenshot_page.png": "系统运行截图（页面实际访问）",
    "sim_waveform.png": "仿真波形示意图（五级流水）",
}

FIGURE_SOURCE = {
    "metrics_target_vs_actual.png": "数据来源：project.json design.metrics，合成演示数据",
    "run_duration.png": "数据来源：project.json design.runs，合成演示数据",
    "chapter_words.png": "数据来源：project.json thesis.chapters，合成演示数据",
    "screenshot_page.png": "数据来源：runner 无头浏览器对本地服务的真实截屏",
    "sim_waveform.png": "数据来源：iverilog/vvp 仿真日志（$finish 时间换算 latency），示意波形",
}
FIGURE_SOURCE_DEFAULT = "数据来源：project.json design，合成演示数据"


def figure_caption(art: Any, index: int) -> str:
    """生成“图 3-1 标题（数据来源：…）”形式的图注。"""
    name = Path(art.path).name
    title = FIGURE_TITLES.get(name, "系统运行结果图")
    source = FIGURE_SOURCE.get(name, FIGURE_SOURCE_DEFAULT)
    return f"图 3-{index} {title}（{source}）"


def trace_rows(project: Project) -> list[dict]:
    """溯源附录行：claim 编号 / 章节 / 证据指向（含解析状态）。"""
    rows: list[dict] = []
    for claim in project.thesis.claims:
        obj, err = resolve_evidence(project, claim.evidence.ref)
        ref = claim.evidence.ref
        if err:
            ref = f"{ref}（未解析：{err}）"
        rows.append({"claim": claim.id, "chapter": claim.chapter, "ref": ref})
    return rows


def _citation_kind(cite: Any) -> str:
    """优先按 raw 中 GB/T 7714 类型标记（[J]/[C]/[M]/[S]/[D]/[EB/OL]）选模板；
    无标记时再退回启发式（DOI 期刊；标准号；URL 网页；venue 会议；专著）。"""
    raw = getattr(cite, "raw", "") or ""
    tag = re.search(r"\[(J|C|M|S|D|EB/OL|N|R)\]", raw)
    tag_map = {"J": "journal", "C": "conference", "M": "book", "S": "standard",
               "D": "book", "N": "journal", "R": "journal", "EB/OL": "web"}
    if tag:
        return tag_map.get(tag.group(1), "default")
    blob = f"{cite.title or ''} {cite.venue or ''} {cite.raw or ''}"
    if cite.doi:
        return "journal"
    if re.search(r"GB/?T|国家标准|标准全文", blob):
        return "standard"
    if cite.url:
        return "web"
    if cite.venue:
        return "conference"
    return "book"


def _cite_year(cite: Any) -> str:
    return str(cite.year) if cite.year else "出版年不详"


def citation_text(cite: Any, style_cfg: dict, access_date: str = "") -> str:
    """按引用样式 yaml 拼装一条题录；未核验条目显式标“待核验”。"""
    tpls = style_cfg.get("templates", {})
    suffix = style_cfg.get("unverified_suffix", "（待核验）")
    pending = style_cfg.get("pending_title", "（待补充文献题录）")

    authors = ", ".join(cite.authors) if cite.authors else "佚名"
    title = cite.title or pending
    venue = cite.venue or ""
    year = _cite_year(cite)
    url = cite.url or ""
    kind = _citation_kind(cite)

    fields = {"id": cite.id, "authors": authors, "title": title, "venue": venue,
              "year": year, "url": url, "access_date": access_date or "出版年不详"}
    text = tpls.get(kind, tpls.get("default")).format(**fields)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"(?<=[一-鿿])\s+(?=[一-鿿])", "", text)
    text = re.sub(r"\.{2,}", ".", text).rstrip("。；;，, ")
    if cite.exists is not True:
        text = f"{text} {suffix}"
        note = re.search(r"（[^）]*(?:待核|待填)[^）]*）\s*$", cite.raw or "")
        if note and note.group(0) not in text:
            text += " " + note.group(0)
    return text.strip()
