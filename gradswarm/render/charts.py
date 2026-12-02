"""由 project.json 真实数据生成图表（matplotlib Agg，英文轴标签，避免中文豆腐块）。

图严格写到传入的 ``out_dir`` 根下，不再自建 ``figures/`` 子目录；``kind=chart``
产物登记回 ``project.design.artifacts``。图注带数据来源标注，避免被当成真实监测结果。
没有真实数据时不硬凑图。
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from gradswarm.core.schema import Artifact, Project, now_iso  # noqa: E402

_NUM_RE = re.compile(r"\d+(?:\.\d+)?")
SOURCE_NOTE = "source: project.json design.metrics (synthetic demo data)"


def _setup_cjk_font() -> None:
    """按平台挑一个可用的 CJK 字体，避免中文单位/标签渲染成豆腐块。"""
    from matplotlib import font_manager

    candidates = [
        "Microsoft YaHei", "SimHei", "SimSun",          # Windows
        "PingFang SC", "Heiti SC", "Arial Unicode MS",   # macOS
        "Noto Sans CJK SC", "Noto Sans CJK", "WenQuanYi Micro Hei",  # Linux
    ]
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in candidates:
        if name in installed:
            plt.rcParams["font.sans-serif"] = [name] + list(plt.rcParams.get("font.sans-serif", []))
            break
    plt.rcParams["axes.unicode_minus"] = False


_setup_cjk_font()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _numeric_target(target: str) -> float | None:
    m = _NUM_RE.search(target or "")
    return float(m.group()) if m else None


def _next_artifact_id(project: Project) -> str:
    nums = [int(a.id[3:]) for a in project.design.artifacts
            if a.id.startswith("ART") and a.id[3:].isdigit()]
    return f"ART{max(nums, default=0) + 1}"


def _register(project: Project, out_dir: Path, path: Path) -> None:
    rel = path.relative_to(out_dir).as_posix()
    # 同一文件重复导出时先移除旧的 chart 登记，避免同图被嵌入多遍
    project.design.artifacts = [
        a for a in project.design.artifacts
        if not (a.kind == "chart" and a.path == rel)
    ]
    project.design.artifacts.append(
        Artifact(
            id=_next_artifact_id(project),
            kind="chart",
            path=rel,
            produced_by="render.charts",
            sha256=_sha256(path),
            bytes=path.stat().st_size,
            created_at=now_iso(),
        )
    )


def render_charts(project: Project, out_dir: Path) -> list[Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    produced: list[Path] = []

    # 图 1：指标 target vs actual（真实 metrics，value 为空的不画）
    metrics = [m for m in project.design.metrics if m.value is not None]
    if metrics:
        labels = [m.id for m in metrics]
        actual = [float(m.value) for m in metrics]
        targets = [_numeric_target(m.target) for m in metrics]
        unit = next((m.unit for m in metrics if m.unit), "value")
        x = range(len(labels))
        fig, ax = plt.subplots(figsize=(6, 3.6))
        ax.bar([i - 0.2 for i in x], actual, width=0.4, label="actual")
        if any(t is not None for t in targets):
            ax.bar([i + 0.2 for i in x], [t or 0 for t in targets], width=0.4, label="target")
        ax.set_ylabel(unit)
        ax.set_xticks(list(x))
        ax.set_xticklabels(labels)
        ax.set_title("Metrics: target vs actual")
        ax.legend()
        fig.text(0.01, 0.01, SOURCE_NOTE, fontsize=7, color="#555555")
        fig.tight_layout(rect=(0, 0.06, 1, 1))
        p = out_dir / "metrics_target_vs_actual.png"
        fig.savefig(p, dpi=150)
        plt.close(fig)
        produced.append(p)
        _register(project, out_dir, p)

    # 图 2：优先 run 耗时；没有 run 时退化为章节字数
    if project.design.runs:
        runs = project.design.runs
        labels = [r.id for r in runs]
        durations = [float(r.duration_s) for r in runs]
        fig, ax = plt.subplots(figsize=(6, 3.6))
        ax.bar(labels, durations, color="#4C78A8")
        ax.set_ylabel("duration (s)")
        ax.set_title("Run wall-clock duration")
        fig.text(0.01, 0.01, SOURCE_NOTE, fontsize=7, color="#555555")
        fig.tight_layout(rect=(0, 0.06, 1, 1))
        p = out_dir / "run_duration.png"
        fig.savefig(p, dpi=150)
        plt.close(fig)
        produced.append(p)
        _register(project, out_dir, p)
    elif project.thesis.chapters:
        labels = [f"ch {c.no}" for c in project.thesis.chapters]
        words = [int(c.words or 0) for c in project.thesis.chapters]
        fig, ax = plt.subplots(figsize=(6, 3.6))
        ax.bar(labels, words, color="#59A14F")
        ax.set_ylabel("word count")
        ax.set_title("Chapter length")
        fig.text(0.01, 0.01, SOURCE_NOTE, fontsize=7, color="#555555")
        fig.tight_layout(rect=(0, 0.06, 1, 1))
        p = out_dir / "chapter_words.png"
        fig.savefig(p, dpi=150)
        plt.close(fig)
        produced.append(p)
        _register(project, out_dir, p)

    return produced


# --------------------------------------------------------------------------- #
# 证据图表集：一次生成 ≥5 张，全部基于 project 真实字段，不引入虚构数据
# --------------------------------------------------------------------------- #
def _drop_registered(project: Project, names: set[str]) -> None:
    project.design.artifacts = [
        a for a in project.design.artifacts
        if not (a.kind == "chart" and Path(a.path).name in names)
    ]


def render_evidence_figures(project: Project, fig_dir: Path) -> list[Path]:
    """生成 5 张证据图并登记为 kind=chart；幂等，可重复调用。"""
    fig_dir = Path(fig_dir)
    fig_dir.mkdir(parents=True, exist_ok=True)
    names = {
        "metrics_target_vs_actual.png", "run_duration.png", "chapter_words.png",
        "module_structure.png", "experiment_overview.png",
    }
    _drop_registered(project, names)
    out: list[Path] = []

    # 1. 指标实测值
    metrics = [m for m in project.design.metrics if m.value is not None]
    if metrics:
        fig, ax = plt.subplots(figsize=(6, 3.6))
        ax.bar([m.id for m in metrics], [float(m.value) for m in metrics], color="#4C78A8")
        ax.set_ylabel(next((m.unit for m in metrics), "value"))
        ax.set_title("Measured metrics")
        fig.tight_layout()
        p = fig_dir / "metrics_target_vs_actual.png"
        fig.savefig(p, dpi=150); plt.close(fig); out.append(p); _register(project, fig_dir, p)

    # 2. 运行耗时
    if project.design.runs:
        fig, ax = plt.subplots(figsize=(6, 3.6))
        ax.bar([r.id for r in project.design.runs],
               [float(r.duration_s) for r in project.design.runs], color="#F58518")
        ax.set_ylabel("duration (s)"); ax.set_title("Run duration")
        fig.tight_layout()
        p = fig_dir / "run_duration.png"
        fig.savefig(p, dpi=150); plt.close(fig); out.append(p); _register(project, fig_dir, p)

    # 3. 章节篇幅
    if project.thesis.chapters:
        fig, ax = plt.subplots(figsize=(6, 3.6))
        ax.bar([f"ch {c.no}" for c in project.thesis.chapters],
               [int(c.words or 0) for c in project.thesis.chapters], color="#59A14F")
        ax.set_ylabel("word count"); ax.set_title("Chapter length")
        fig.tight_layout()
        p = fig_dir / "chapter_words.png"
        fig.savefig(p, dpi=150); plt.close(fig); out.append(p); _register(project, fig_dir, p)

    # 4. 模块结构（每个模块的接口数，反映结构复杂度）
    modules = project.design.architecture.modules
    if modules:
        fig, ax = plt.subplots(figsize=(6, 3.6))
        ax.bar([m.id for m in modules],
               [len(m.interfaces) for m in modules], color="#B279A2")
        ax.set_ylabel("interface count"); ax.set_title("Module interface structure")
        fig.tight_layout()
        p = fig_dir / "module_structure.png"
        fig.savefig(p, dpi=150); plt.close(fig); out.append(p); _register(project, fig_dir, p)

    # 5. 实验状态分布
    if project.design.experiments:
        statuses = [e.status or "planned" for e in project.design.experiments]
        counts = {s: statuses.count(s) for s in set(statuses)}
        fig, ax = plt.subplots(figsize=(6, 3.6))
        ax.bar(list(counts.keys()), list(counts.values()), color="#FF9DA6")
        ax.set_ylabel("count"); ax.set_title("Experiment status")
        fig.tight_layout()
        p = fig_dir / "experiment_overview.png"
        fig.savefig(p, dpi=150); plt.close(fig); out.append(p); _register(project, fig_dir, p)

    return out
