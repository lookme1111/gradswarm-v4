"""批量生产：读题目清单，逐个无人值守生成毕业设计+论文，并出批量汇总报告。

每个题目落到独立目录、互不污染；单题失败不影响其余题目，最终汇总各题
合格状态与卡点，对应"批量生产、省掉人工反复检查修改"的目标。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional


def _load_topic_refs(list_file: Path) -> list[str]:
    """读取题目清单：每行一个 topic 路径或 id，支持 # 注释与空行。"""
    refs: list[str] = []
    for line in Path(list_file).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        refs.append(line)
    return refs


def _build_pilot(run_dir: Path, profile_name: str, seed: int):
    """为单个 run 组装 AutoPilot（与 CLI auto 同构）。"""
    from gradswarm.core import config as cfg, store as store_mod, router as router_mod
    from gradswarm.core import logbook as lb_mod, autopilot as ap_mod, quality as q_mod
    from gradswarm.cli import _build_agents, ROOT

    models_cfg = cfg.load_models_cfg()
    store = store_mod.ProjectStore.load(run_dir)
    router = router_mod.ModelRouter(models_cfg, profile_name)
    logbook = lb_mod.Logbook(run_dir)
    profile_cfg = cfg.load_profile_cfg(ROOT)
    quality = q_mod.load_quality()
    agents = _build_agents()
    pilot = ap_mod.AutoPilot(store, router, profile_cfg, logbook, agents, quality)
    return pilot, store


def run_batch(
    list_file: str | Path,
    out_root: str | Path,
    *,
    mock: bool = True,
    profile: Optional[str] = None,
    seed: int = 42,
) -> dict[str, Any]:
    """按清单批量执行，返回汇总并把报告写入 out_root。"""
    from gradswarm.core import config as cfg, store as store_mod

    out_root = Path(out_root).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    refs = _load_topic_refs(Path(list_file))

    profile_name = "mock" if mock else (profile or "mock")
    items: list[dict[str, Any]] = []
    for ref in refs:
        topic = cfg.load_topic(ref)
        run_dir = out_root / topic.id
        store_mod.ProjectStore.create(
            topic, run_dir, mode="mock" if mock else "live",
            seed=seed, profile=profile_name,
        )
        pilot, _store = _build_pilot(run_dir, profile_name, seed)
        report = pilot.run()
        final = report["final"]
        items.append({
            "topic_id": topic.id,
            "title": topic.title,
            "run_dir": str(run_dir),
            "overall": final["overall"],
            "blocked_at": final["blocked_at"],
            "stages": {
                st: {"status": oc["status"], "rounds": oc["rounds"]}
                for st, oc in report["stages"].items()
            },
            "open_findings": final["open_findings"],
        })

    passed = [x for x in items if x["overall"] in ("pass", "pass_warn")]
    summary = {
        "total": len(items),
        "passed": len(passed),
        "failed": len(items) - len(passed),
        "out_root": str(out_root),
        "items": items,
    }

    (out_root / "batch_report.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_root / "batch_report.md").write_text(_to_markdown(summary), encoding="utf-8")
    return summary


def _to_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "# 批量生产汇总报告",
        "",
        f"共 {summary['total']} 题；合格 {summary['passed']}；失败 {summary['failed']}。",
        "",
        "| 题目 | 总体 | 卡点 | 目录 |",
        "| --- | --- | --- | --- |",
    ]
    for x in summary["items"]:
        lines.append(
            f"| {x['title']} | {x['overall']} | {x['blocked_at'] or '无'} | {x['run_dir']} |"
        )
    return "\n".join(lines) + "\n"
