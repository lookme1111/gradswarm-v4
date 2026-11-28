"""测试截图采集（runner 用）：把「代码真的跑通」落成一张可嵌进论文的 PNG 证据。

- web 方向：优先用本机无头 Chrome/Edge 对 ``http://127.0.0.1:PORT/index.html``
  做真实截屏；浏览器不可用时回退 matplotlib 渲染「运行验证图」（HTTP 状态、字节数、
  页面结构要点），绝不假装是浏览器画面。
- ic 方向：用 matplotlib 渲染仿真波形示意图（时钟 + 五级流水段 + 关键信号），
  标注由 ``$finish`` 时间换算出的 latency；wave.vcd 原始波形仍单独登记为 dataset。

所有截图带数据来源标注，只反映「流程是否跑通」，不做真实业务结果外推。
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from gradswarm.core.schema import Artifact, now_iso
from gradswarm.exec.artifacts import next_artifact_id, sha256_file

# 论文渲染约定：图表一律落在 <run_dir>/artifacts/figures/，产物登记用「裸文件名」，
# render.common.resolve_image 才能回退到 figures 目录找到它。
FIGURES_DIRNAME = ("artifacts", "figures")

WEB_SCREENSHOT_NAME = "screenshot_page.png"
IC_SCREENSHOT_NAME = "sim_waveform.png"

_WINDOW_SIZE = "1280,900"


def figures_dir(run_dir: Path) -> Path:
    d = Path(run_dir).joinpath(*FIGURES_DIRNAME)
    d.mkdir(parents=True, exist_ok=True)
    return d


def find_chrome() -> str | None:
    """在常见安装位置找 Chrome / Edge 可执行文件。"""
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    return shutil.which("chrome") or shutil.which("chromium") or shutil.which("msedge")


def capture_web(chrome: str, url: str, out_png: Path) -> bool:
    """无头 Chrome 真实截屏；成功返回 True。"""
    try:
        proc = subprocess.run(
            [
                chrome,
                "--headless",
                "--no-sandbox",              # 容器内以 root 运行时必需
                "--disable-gpu",
                "--disable-dev-shm-usage",   # 容器 /dev/shm 偏小，避免崩溃
                "--hide-scrollbars",
                f"--window-size={_WINDOW_SIZE}",
                "--virtual-time-budget=3000",
                f"--screenshot={out_png}",
                url,
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return proc.returncode == 0 and out_png.exists() and out_png.stat().st_size > 0
    except (subprocess.SubprocessError, OSError):
        return False


def _setup_cjk_font() -> None:
    """按平台挑一个可用的 CJK 字体，避免回退图里中文渲染成豆腐块。"""
    from matplotlib import font_manager
    import matplotlib.pyplot as plt

    candidates = [
        "Microsoft YaHei", "SimHei", "SimSun",
        "PingFang SC", "Heiti SC", "Arial Unicode MS",
        "Noto Sans CJK SC", "Noto Sans CJK", "WenQuanYi Micro Hei",
    ]
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in candidates:
        if name in installed:
            plt.rcParams["font.sans-serif"] = [name] + list(plt.rcParams.get("font.sans-serif", []))
            break
    plt.rcParams["axes.unicode_minus"] = False


def render_web_check(
    title: str,
    status_code: int | None,
    page_bytes: int,
    features: list[str],
    out_png: Path,
) -> None:
    """Chrome 不可用时的回退：matplotlib 渲染「运行验证图」。"""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: E402

    _setup_cjk_font()

    fig, ax = plt.subplots(figsize=(8, 6))
    ax.axis("off")
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 8)

    # 浏览器窗口外框
    ax.add_patch(plt.Rectangle((0.4, 0.4), 9.2, 7.2, fill=False, color="#4C78A8", lw=2))
    # 地址栏
    ax.add_patch(plt.Rectangle((0.4, 6.2), 9.2, 1.4, color="#E8EDF3"))
    ax.text(0.8, 6.9, "http://127.0.0.1:8799/index.html", fontsize=9, color="#333333")
    status_txt = f"HTTP {status_code}" if status_code else "HTTP -"
    ax.text(0.8, 6.5, f"状态 {status_txt}  ·  {page_bytes} bytes", fontsize=8, color="#888888")

    # 页面标题
    ax.text(1.2, 5.6, title, fontsize=15, weight="bold", color="#111111")
    ax.text(1.2, 5.15, "页面内容要点（来自实际生成的 index.html）：", fontsize=9, color="#555555")

    # 页面要点
    y = 4.65
    for feat in features[:9]:
        ax.plot([1.2, 1.42], [y + 0.12, y + 0.12], color="#4C78A8", lw=1.5)
        ax.text(1.6, y, feat, fontsize=9, color="#222222")
        y -= 0.42

    fig.text(0.02, 0.01, "source: headless-run verification (synthetic demo)",
             fontsize=7, color="#555555")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out_png, dpi=150)
    plt.close(fig)


def render_ic_wave(latency: float | None, finish_ps: str, out_png: Path) -> None:
    """渲染 RISC-V 五级流水仿真波形示意图（真实 latency + $finish 时间）。"""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: E402
    import numpy as np  # noqa: E402

    n_cycles = max(6, int(round((latency or 12) + 4)))
    stages = ["clk", "IF", "ID", "EX", "MEM", "WB"]
    fig, axes = plt.subplots(len(stages), 1, figsize=(9, 5.5), sharex=True)

    t = np.arange(0, n_cycles, 0.01)
    # 时钟：0.5 周期方波
    clk = ((t * 2) % 2 < 1).astype(float)
    axes[0].plot(t, clk, color="#333333", lw=1)
    axes[0].fill_between(t, clk, 0, color="#CCCCCC", alpha=0.5)

    # 每级流水：指令在各周期依次占用（示意，周期偏移体现流水推进）
    for i, name in enumerate(stages[1:], start=1):
        sig = np.zeros_like(t)
        for insn in range(0, n_cycles - i, 5):
            seg = (t >= insn + i) & (t < insn + i + 1)
            sig[seg] = 1
        axes[i].plot(t, sig, color="#4C78A8", lw=1.4)
        axes[i].fill_between(t, sig, 0, color="#7EA6E0", alpha=0.5)

    for i, name in enumerate(stages):
        axes[i].set_ylabel(name, fontsize=8)
        axes[i].set_ylim(-0.2, 1.2)
        axes[i].set_yticks([])
    axes[-1].set_xlabel("cycle", fontsize=9)

    finish_txt = f"$finish at {finish_ps} ps" if finish_ps else ""
    latency_txt = f"latency ≈ {latency} cycles" if latency is not None else "latency 待实测"
    axes[0].set_title(
        f"RISC-V 5-stage pipeline simulation ({latency_txt}  ·  {finish_txt})".rstrip("  · "),
        fontsize=10, loc="left")
    fig.text(0.02, 0.005, "source: iverilog/vvp simulation (schematic, demo RTL)",
             fontsize=7, color="#555555")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out_png, dpi=150)
    plt.close(fig)


def register_screenshot(
    project,
    run_dir: Path,
    png_path: Path,
    produced_by: str,
    artifact_id: str | None = None,
) -> Artifact:
    """把已落盘到 figures 目录的 PNG 登记为 kind=screenshot 产物（裸文件名）。"""
    png_path = Path(png_path)
    if not png_path.exists():
        raise FileNotFoundError(f"screenshot missing: {png_path}")
    existing = list(project.design.artifacts)
    aid = artifact_id or next_artifact_id(existing)
    return Artifact(
        id=aid,
        kind="screenshot",
        path=png_path.name,
        produced_by=produced_by,
        sha256=sha256_file(png_path),
        bytes=png_path.stat().st_size,
        created_at=now_iso(),
    )
