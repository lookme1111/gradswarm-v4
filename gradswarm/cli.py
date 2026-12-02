"""gradswarm 命令行入口（A4 文件域）。

职责：解析命令行、组装编排链路、把结果翻译成中文可执行提示。
本模块只在顶层导入已冻结的 ``core.schema`` / ``core.errors``；其余 core /
agents / render / verify 模块一律在函数内延迟 import —— 它们由另外三路并行
开发，缺模块时给出清晰提示，不抛崩溃堆栈。

退出码约定（ARCHITECTURE.md §5）：
    0 成功；1 有 blocker / 闸门失败；2 用法错误或环境未就绪。
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Any, Optional

from gradswarm.core.errors import ConfigError, GradswarmError
from gradswarm.core.schema import Citation, Project, now_iso

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUN_DIR = "runs/demo"
DEFAULT_TOPIC = "config/topics/demo_airq.yaml"

# 退出码
OK = 0
BLOCKER = 1
USAGE = 2


# --------------------------------------------------------------------------- #
# 命令 → 阶段映射（阶段名与 core.orchestrator.STAGES 对齐，见 ARCHITECTURE §3）
# --------------------------------------------------------------------------- #
STAGE_TO_CMD: dict[str, str] = {
    "scope": "plan",
    "survey": "plan",
    "architect": "plan",
    "builder": "build",
    "runner": "run",
    "writer": "write",
    "reviewer": "review",
    "defender": "defend",
}

CMD_STAGES: dict[str, list[str]] = {
    "plan": ["scope", "survey", "architect"],
    "build": ["builder"],
    "run": ["runner"],
    "write": ["writer"],
    "review": ["reviewer"],
    "defend": ["defender"],
}

# agent 注册表集中在 CLI（core 不反向 import agents，避免循环依赖）。
# (stage, 模块路径)。类名在集成轮对齐：模块可暴露实例 ``agent`` / 工厂
# ``build_agent()``，或暴露 ``<Stage>Agent`` 类，三者任一即可被识别。
AGENT_SPECS: list[tuple[str, str]] = [
    ("scope", "gradswarm.agents.design.scope"),
    ("survey", "gradswarm.agents.design.survey"),
    ("architect", "gradswarm.agents.design.architect"),
    ("builder", "gradswarm.agents.design.builder"),
    ("runner", "gradswarm.agents.design.runner"),
    ("writer", "gradswarm.agents.thesis.writer"),
    ("reviewer", "gradswarm.agents.thesis.reviewer"),
    ("defender", "gradswarm.agents.thesis.defender"),
]

ALL_STAGES = [s for s, _ in AGENT_SPECS]


# --------------------------------------------------------------------------- #
# 延迟加载工具
# --------------------------------------------------------------------------- #
def _require(module_name: str):
    """函数内延迟 import；模块未就绪时抛 GradswarmError（退出码 2）。"""
    try:
        return importlib.import_module(module_name)
    except ImportError as exc:
        raise GradswarmError(
            f"模块 {module_name} 尚未就绪（core / agents / render / verify 正在并行开发）。\n"
            "骨架阶段可先运行：python3 -m gradswarm --help、python3 -m gradswarm doctor、"
            "python3 -m gradswarm status；端到端流程由集成轮打通。\n"
            f"原始错误：{exc}"
        ) from exc


def _resolve_run_dir(value: str) -> Path:
    p = Path(value).expanduser()
    if not p.is_absolute():
        p = Path.cwd() / p
    return p.resolve()


def _require_project(run_dir: Path) -> Path:
    proj = run_dir / "project.json"
    if not proj.exists():
        raise ConfigError(
            f"运行目录里没有 project.json：{run_dir}\n"
            f"先执行初始化：python3 -m gradswarm init --topic {DEFAULT_TOPIC} "
            f"--run-dir {run_dir} --mode mock"
        )
    return proj


def _instantiate_agent(module: Any, stage: str):
    """从 agent 模块识别实例 / 工厂 / 类，返回 agent 实例。"""
    # 1) 模块级实例 ``agent``
    inst = getattr(module, "agent", None)
    if inst is not None:
        return inst() if callable(inst) and not hasattr(inst, "stage") else inst
    # 2) 工厂 ``build_agent``
    factory = getattr(module, "build_agent", None)
    if callable(factory):
        return factory()
    # 3) 类名候选
    for cls_name in (f"{stage.title()}Agent", "Agent"):
        cls = getattr(module, cls_name, None)
        if isinstance(cls, type):
            return cls()
    raise GradswarmError(f"agent 模块 {module.__name__} 未暴露可用的 agent 实例或类")


def _build_agents() -> dict[str, Any]:
    agents: dict[str, Any] = {}
    for stage, mod_name in AGENT_SPECS:
        mod = _require(mod_name)
        agents[stage] = _instantiate_agent(mod, stage)
    return agents


# --------------------------------------------------------------------------- #
# 参数解析
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--run-dir", default=DEFAULT_RUN_DIR, help="运行目录（默认 runs/demo）")
    common.add_argument("--debug", action="store_true", help="打印完整 traceback")

    parser = argparse.ArgumentParser(
        prog="gradswarm",
        description="双轨毕业设计 + 论文 swarm：一份 project.json 驱动可运行工程与可溯源论文。",
        parents=[common],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="<command>")

    # init
    p_init = sub.add_parser("init", parents=[common], help="初始化一次运行（生成 project.json）")
    p_init.add_argument("--topic", default=DEFAULT_TOPIC, help="题目配置 .yaml/.json，或 config/topics/ 下的 topic id")
    p_init.add_argument("--mode", choices=["mock", "live"], default="mock", help="mock 离线 / live 调大模型")
    p_init.add_argument("--profile", default=None, help="模型档名（覆盖 .env 与 models.yaml）")
    p_init.add_argument("--seed", type=int, default=42, help="随机种子（mock 同种子输出稳定）")

    def add_stage_cmd(name: str, help_text: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, parents=[common], help=help_text)
        p.add_argument("--mock", action="store_true", help="强制离线 mock，不调任何大模型")
        p.add_argument("--profile", default=None, help="模型档名（覆盖默认配置）")
        return p

    add_stage_cmd("plan", "设计轨前半段：scope + survey + architect")
    add_stage_cmd("build", "设计轨：builder 生成工程代码")
    add_stage_cmd("run", "设计轨：runner 在子进程真执行并记录日志")
    add_stage_cmd("write", "论文轨：writer 写前三章")
    add_stage_cmd("review", "论文轨：reviewer 审稿")
    add_stage_cmd("defend", "论文轨：defender 生成答辩问题")
    add_stage_cmd("all", "全流程：全部阶段 + verify + export")
    add_stage_cmd("auto", "无人值守：自动生成→评审→修复闭环，直到合格（推荐）")
    add_stage_cmd("export", "渲染产物：Markdown / LaTeX / DOCX / 图表")

    p_batch = sub.add_parser("batch", parents=[common],
                             help="批量生产：读题目清单逐个 auto，独立目录并出批量报告")
    p_batch.add_argument("--topics", required=True, help="题目清单文件（每行一个 topic 路径或 id，# 注释）")
    p_batch.add_argument("--out-root", default="runs/batch", help="批量输出根目录（默认 runs/batch）")
    p_batch.add_argument("--mock", action="store_true", help="强制离线 mock，不调任何大模型")
    p_batch.add_argument("--profile", default=None, help="模型档名（live 时覆盖默认配置）")
    p_batch.add_argument("--seed", type=int, default=42, help="随机种子")

    p_verify = sub.add_parser("verify", parents=[common], help="引用核验 + 数字溯源核验")
    p_verify.add_argument("--offline", action="store_true", help="不联网核验引用")
    p_verify.add_argument("--mock", action="store_true", help="强制离线 mock")

    p_status = sub.add_parser("status", parents=[common], help="查看运行状态与产物计数")
    p_status.add_argument("--json", action="store_true", help="输出机器可读 JSON")

    p_lit = sub.add_parser("literature", parents=[common], help="联网检索参考文献（crossref/arxiv/semantic_scholar）")
    p_lit.add_argument("--query", required=True, help="检索词，如 'RISC-V pipeline processor'")
    p_lit.add_argument("--source", default="crossref,arxiv,semantic_scholar",
                       help="逗号分隔来源（默认 crossref,arxiv,semantic_scholar）")
    p_lit.add_argument("--limit", type=int, default=5, help="每源最多条数（默认 5）")
    p_lit.add_argument("--save", action="store_true", help="把结果写入 --run-dir 的 thesis.citations")
    p_lit.add_argument("--json", action="store_true", help="输出机器可读 JSON")

    sub.add_parser("doctor", parents=[common], help="环境 / 依赖 / 密钥 / 目录自检")
    return parser


# --------------------------------------------------------------------------- #
# 命令实现
# --------------------------------------------------------------------------- #
def cmd_init(args: argparse.Namespace) -> int:
    config = _require("gradswarm.core.config")
    store_mod = _require("gradswarm.core.store")

    topic = config.load_topic(args.topic)
    env = config.load_env()
    models_cfg = config.load_models_cfg()
    profile_name = args.profile
    if not profile_name:
        profile_name, _profile_dict = config.resolve_profile(models_cfg, env, None)

    run_dir = _resolve_run_dir(args.run_dir)
    store_mod.ProjectStore.create(
        topic, run_dir, mode=args.mode, seed=args.seed, profile=profile_name
    )
    print(f"[init] 运行目录：{run_dir}")
    print(f"[init] 事实源：{run_dir / 'project.json'}")
    print(f"[init] 题目：{topic.title}")
    print(f"[init] 模式：{args.mode}　模型档：{profile_name}　种子：{args.seed}")
    print(f"[init] 下一步：python3 -m gradswarm plan --run-dir {run_dir} --mock")
    return OK


def _load_pipeline(args: argparse.Namespace):
    """组装 store / router / logbook / sandbox / agents / orchestrator。"""
    run_dir = _resolve_run_dir(args.run_dir)
    _require_project(run_dir)

    config = _require("gradswarm.core.config")
    store_mod = _require("gradswarm.core.store")
    router_mod = _require("gradswarm.core.router")
    logbook_mod = _require("gradswarm.core.logbook")
    sandbox_mod = _require("gradswarm.exec.sandbox")
    orch_mod = _require("gradswarm.core.orchestrator")

    env = config.load_env()
    models_cfg = config.load_models_cfg()
    profile_name = args.profile
    if args.mock:
        profile_name = "mock"
    elif not profile_name:
        profile_name, _ = config.resolve_profile(models_cfg, env, None)

    store = store_mod.ProjectStore.load(run_dir)
    router = router_mod.ModelRouter(models_cfg, profile_name)
    logbook = logbook_mod.Logbook(run_dir)
    sandbox = sandbox_mod.Sandbox(run_dir, mode=env.get("GRADSWARM_SANDBOX", "auto"))
    profile_cfg = config.load_profile_cfg(ROOT)
    agents = _build_agents()
    orch = orch_mod.Orchestrator(store, router, profile_cfg, logbook, agents)
    return run_dir, store, orch, router


def _stage_failed(outcome: dict[str, Any]) -> list[str]:
    issues = outcome.get("issues", []) or []
    return [str(i) for i in issues]


def cmd_pipeline(args: argparse.Namespace, stages: list[str],
                 run_verify: bool = False, run_export: bool = False) -> int:
    run_dir, store, orch, router = _load_pipeline(args)
    blocker = False

    outcome_all: dict[str, Any] = {}
    for stage in stages:
        print(f"[run] 阶段 {stage} …")
        outcome = orch.run_stage(stage)
        outcome_all[stage] = outcome
        status = outcome.get("status", "?") if isinstance(outcome, dict) else "?"
        issues = _stage_failed(outcome) if isinstance(outcome, dict) else []
        if status == "fail" or issues:
            blocker = True
            cmd = STAGE_TO_CMD.get(stage, stage)
            print(f"[卡点] 阶段 {stage} 未通过：")
            for i in issues:
                print(f"  - {i}")
            print(f"[返工] 下一条命令：python3 -m gradswarm {cmd} --run-dir {run_dir} --mock")
            break
        print(f"[完成] 阶段 {stage}")

    if not blocker and run_verify:
        code = cmd_verify(args, store=store)
        if code == BLOCKER:
            blocker = True

    if not blocker and run_export:
        code = cmd_export(args, store=store)
        if code != OK:
            blocker = True

    if blocker:
        return BLOCKER
    print(f"[全部完成] 运行目录：{run_dir}")
    return OK


def cmd_plan(args: argparse.Namespace) -> int:
    return cmd_pipeline(args, CMD_STAGES["plan"])


def cmd_build(args: argparse.Namespace) -> int:
    return cmd_pipeline(args, CMD_STAGES["build"])


def cmd_run(args: argparse.Namespace) -> int:
    return cmd_pipeline(args, CMD_STAGES["run"])


def cmd_write(args: argparse.Namespace) -> int:
    return cmd_pipeline(args, CMD_STAGES["write"])


def cmd_review(args: argparse.Namespace) -> int:
    return cmd_pipeline(args, CMD_STAGES["review"])


def cmd_defend(args: argparse.Namespace) -> int:
    return cmd_pipeline(args, CMD_STAGES["defend"])


def cmd_all(args: argparse.Namespace) -> int:
    return cmd_pipeline(args, ALL_STAGES, run_verify=True, run_export=True)


def cmd_auto(args: argparse.Namespace) -> int:
    """无人值守自动闭环：生成→评审→修复，直到合格，并打印质量报告。"""
    autopilot_mod = _require("gradswarm.core.autopilot")
    quality_mod = _require("gradswarm.core.quality")

    run_dir = _resolve_run_dir(args.run_dir)
    _require_project(run_dir)

    config = _require("gradswarm.core.config")
    store_mod = _require("gradswarm.core.store")
    router_mod = _require("gradswarm.core.router")
    logbook_mod = _require("gradswarm.core.logbook")

    env = config.load_env()
    models_cfg = config.load_models_cfg()
    profile_name = args.profile
    if args.mock:
        profile_name = "mock"
    elif not profile_name:
        profile_name, _ = config.resolve_profile(models_cfg, env, None)

    store = store_mod.ProjectStore.load(run_dir)
    router = router_mod.ModelRouter(models_cfg, profile_name)
    logbook = logbook_mod.Logbook(run_dir)
    profile_cfg = config.load_profile_cfg(ROOT)
    quality = quality_mod.load_quality()
    agents = _build_agents()

    pilot = autopilot_mod.AutoPilot(
        store, router, profile_cfg, logbook, agents, quality
    )
    print(f"[auto] 开始无人值守闭环：{run_dir}（模式档：{profile_name}，"
          f"每阶段最多 {quality['autopilot']['max_rounds']} 轮）")

    report = pilot.run()

    print("\n===== 各阶段结果 =====")
    for stage, oc in report["stages"].items():
        tag = {"pass": "✓ 合格", "pass_warn": "△ 带警告放行", "fail": "✗ 失败"}.get(
            oc["status"], oc["status"])
        print(f"  {stage:<10} {tag}　轮次 {oc['rounds']}")
        for issue in oc["open_issues"]:
            print(f"      - {issue}")

    final = report["final"]
    print("\n===== 最终质量审计 =====")
    print(f"  总体：{final['overall']}　卡点：{final['blocked_at'] or '无'}")
    for issue in final["open_findings"]:
        print(f"  - {issue}")

    # 合格后自动导出可交稿产物
    if final["overall"] in ("pass", "pass_warn"):
        print("\n[auto] 已合格，自动导出交稿产物 …")
        cmd_export(args, store=store)
        return OK
    return BLOCKER


def cmd_batch(args: argparse.Namespace) -> int:
    """批量生产：读清单逐个无人值守生成，独立目录，出批量汇总报告。"""
    batch_mod = _require("gradswarm.core.batch")
    out_root = _resolve_run_dir(args.out_root)
    print(f"[batch] 读取题目清单：{args.topics}；输出根：{out_root}（mock={args.mock}）")
    summary = batch_mod.run_batch(
        args.topics, out_root, mock=args.mock, profile=args.profile, seed=args.seed,
    )
    print("\n===== 批量结果 =====")
    for x in summary["items"]:
        tag = "✓" if x["overall"] in ("pass", "pass_warn") else "✗"
        print(f"  {tag} {x['title']} → {x['overall']}（卡点：{x['blocked_at'] or '无'}）")
    print(f"\n[batch] 共 {summary['total']}，合格 {summary['passed']}，失败 {summary['failed']}")
    print(f"[batch] 报告：{out_root / 'batch_report.md'}")
    print(f"[batch] 机器报告：{out_root / 'batch_report.json'}")
    return OK if summary["failed"] == 0 else BLOCKER


def _next_artifact_id(project: Project) -> str:
    nums = [int(a.id[3:]) for a in project.design.artifacts if a.id.startswith("ART") and a.id[3:].isdigit()]
    return f"ART{max(nums, default=0) + 1}"


def _pdf_page_count(pdf: Path, log_file: Path) -> Optional[int]:
    """优先 pdfinfo；兜底解析 xelatex log 的 ``Output written on ... (N pages)``。"""
    info = shutil.which("pdfinfo")
    if info:
        try:
            proc = subprocess.run([info, str(pdf)], capture_output=True, text=True, timeout=30)
            for line in proc.stdout.splitlines():
                if line.lower().startswith("pages:"):
                    return int(line.split(":", 1)[1].strip())
        except Exception:  # noqa: BLE001
            pass
    if log_file.exists():
        m = re.search(r"Output written on .*?\((\d+) pages", log_file.read_text(encoding="utf-8", errors="ignore"))
        if m:
            return int(m.group(1))
    return None


def _compile_pdf(tex_path: Path) -> tuple[Optional[Path], Optional[int], str, bool]:
    """编译 thesis.tex 两遍（第二遍解目录与交叉引用）。

    返回 ``(pdf_path, pages, log_tail, skipped)``；失败不抛异常，由调用方决定是否致命。
    """
    if not shutil.which("xelatex"):
        return None, None, "", True
    out_dir = tex_path.parent
    log_tail = ""
    for _ in range(2):
        proc = subprocess.run(
            ["xelatex", "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
            cwd=out_dir, capture_output=True, text=True, timeout=120,
        )
        log_tail = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0:
            return None, None, log_tail, False
    pdf = out_dir / "thesis.pdf"
    if not pdf.exists():
        return None, None, log_tail, False
    pages = _pdf_page_count(pdf, out_dir / "thesis.log")
    return pdf, pages, log_tail, False


def cmd_export(args: argparse.Namespace, store: Any = None) -> int:
    run_dir = _resolve_run_dir(args.run_dir)
    _require_project(run_dir)
    render_mod = _require("gradswarm.render")
    if store is None:
        store_mod = _require("gradswarm.core.store")
        store = store_mod.ProjectStore.load(run_dir)
    project = store.project

    template_dir = ROOT / "templates" / "thesis" / (project.topic.school_template or "generic")
    out_dir = run_dir / "artifacts" / "thesis"
    out_dir.mkdir(parents=True, exist_ok=True)

    produced: list[Path] = []
    tex_path: Optional[Path] = None
    try:
        produced.append(Path(render_mod.render_markdown(project, out_dir)))
    except AttributeError:
        print("[export] render.markdown 尚未就绪")
    try:
        tex_path = Path(render_mod.render_latex(project, out_dir, template_dir))
        produced.append(tex_path)
    except AttributeError:
        print("[export] render.latex 尚未就绪")
    try:
        produced.append(Path(render_mod.render_docx(project, out_dir, template_dir)))
    except AttributeError:
        print("[export] render.docx 尚未就绪")
    try:
        # 图表约定：render_charts 直接把图写入传入目录根，这里传 figures 目录本身，避免双写
        figures_dir = run_dir / "artifacts" / "figures"
        produced.extend(Path(p) for p in render_mod.render_charts(project, figures_dir))
    except AttributeError:
        print("[export] render.charts 尚未就绪")

    # PDF：xelatex 存在则编译两遍；失败不致命，保留 tex，先用 docx 交稿。
    if tex_path is not None:
        pdf, pages, log_tail, skipped = _compile_pdf(tex_path)
        if skipped:
            print("[export] 未检测到 xelatex，跳过 PDF 编译；交稿用 artifacts/thesis/thesis.docx")
        elif pdf is not None:
            produced.append(pdf)
            page_text = f"，{pages} 页" if pages is not None else ""
            print(f"[export] PDF：{pdf.resolve()}{page_text}")
            try:
                store.add_artifacts([{
                    "id": _next_artifact_id(project),
                    "kind": "doc",
                    "path": str(pdf),
                    "produced_by": "render.pdf",
                    "created_at": now_iso(),
                }])
                store.save()
            except Exception as exc:  # noqa: BLE001 - 登记失败不影响产物本身
                print(f"[export] PDF 产物登记回 project.json 失败：{exc}")
        else:
            print("[export] PDF 编译失败，先用 docx 交稿；tex 已保留在 artifacts/thesis/")
            for line in [ln for ln in log_tail.splitlines() if ln.strip()][-3:]:
                print(f"  - {line.strip()}")

    print("[export] 产物：")
    for p in produced:
        print(f"  - {p.resolve()}")
    return OK


def cmd_verify(args: argparse.Namespace, store: Any = None) -> int:
    run_dir = _resolve_run_dir(args.run_dir)
    _require_project(run_dir)
    trace_mod = _require("gradswarm.verify.traceability")
    cite_mod = _require("gradswarm.verify.citations")
    if store is None:
        store_mod = _require("gradswarm.core.store")
        store = store_mod.ProjectStore.load(run_dir)
    project = store.project

    issues = trace_mod.check_traceability(project, run_dir)
    blockers = [i for i in issues if getattr(i, "severity", "") == "blocker"]
    cit = cite_mod.verify_citations(project, network=not getattr(args, "offline", False))
    try:  # 把核验结果写回事实源，避免"核过了但没落盘"
        store.save()
    except Exception:  # noqa: BLE001 - 保存失败不该掩盖核验结论
        pass

    print(f"[verify] 溯源问题：{len(issues)} 条（blocker {len(blockers)}）")
    for i in issues:
        print(f"  - [{getattr(i, 'severity', '?')}] {getattr(i, 'message', i)}")
    print(f"[verify] 引用：已核验 {cit.get('verified', 0)} / 共 {cit.get('checked', 0)}；"
          f"未核验 {len(cit.get('unverified', []))} 条")
    if blockers:
        print("[verify] 存在 blocker，先修完再导出论文。")
        return BLOCKER
    return OK


def cmd_status(args: argparse.Namespace) -> int:
    run_dir = _resolve_run_dir(args.run_dir)
    proj_path = _require_project(run_dir)
    project = Project.model_validate_json(proj_path.read_text(encoding="utf-8"))

    d = project.design
    t = project.thesis
    summary = {
        "run_dir": str(run_dir),
        "run": project.run.model_dump(exclude_none=True),
        "topic": {
            "title": project.topic.title,
            "major": project.topic.major,
            "degree": project.topic.degree,
            "template": project.topic.school_template,
            "citation_style": project.topic.citation_style,
        },
        "meta": {
            "stage": project.meta.stage,
            "stages_done": project.meta.stages_done,
            "gates": {k: v.status for k, v in project.meta.gates.items()},
        },
        "counts": {
            "requirements": len(project.requirements),
            "approaches": len(d.survey.approaches),
            "modules": len(d.architecture.modules),
            "interfaces": len(d.interfaces),
            "metrics": len(d.metrics),
            "experiments": len(d.experiments),
            "runs": len(d.runs),
            "artifacts": len(d.artifacts),
            "chapters": len(t.chapters),
            "claims": len(t.claims),
            "citations": len(t.citations),
            "review_issues": len(t.review.issues),
            "defense_questions": len(t.defense.questions),
        },
        "artifacts": [a.model_dump(exclude_none=True) for a in d.artifacts],
    }

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return OK

    print(f"gradswarm 运行状态：{run_dir}")
    print(f"运行：{project.run.id}　模式：{project.run.mode}　模型档：{project.run.profile}　"
          f"种子：{project.run.seed}　创建：{project.run.created_at}")
    print(f"题目：{project.topic.title}（{project.topic.major} · {project.topic.degree}）")
    print(f"当前阶段：{project.meta.stage}　已完成：{', '.join(project.meta.stages_done) or '无'}")
    print("\n闸门：")
    if project.meta.gates:
        for stage, g in project.meta.gates.items():
            print(f"  {stage:<12} {g.status}")
    else:
        print("  （尚未产生闸门记录）")
    c = summary["counts"]
    print("\n计数：")
    print(f"  需求 {c['requirements']}　调研方案 {c['approaches']}　模块 {c['modules']}　接口 {c['interfaces']}")
    print(f"  指标 {c['metrics']}　实验 {c['experiments']}　运行 {c['runs']}　产物 {c['artifacts']}")
    print(f"  章节 {c['chapters']}　主张 {c['claims']}　引用 {c['citations']}　答辩问题 {c['defense_questions']}")
    print("\n产物：")
    if d.artifacts:
        for a in d.artifacts:
            print(f"  [{a.kind}] {a.id} → {a.path}")
    else:
        print("  （暂无产物）")
    return OK


# --------------------------------------------------------------------------- #
# doctor（独立实现，不依赖其他轨）
# --------------------------------------------------------------------------- #
def _read_dotenv() -> dict[str, str]:
    env_file = ROOT / ".env"
    out: dict[str, str] = {}
    if not env_file.exists():
        return out
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _env_lookup(name: str, dotenv: dict[str, str]) -> str:
    return os.environ.get(name) or dotenv.get(name, "")


def cmd_doctor(args: argparse.Namespace) -> int:
    dotenv = _read_dotenv()
    problems: list[str] = []

    print("gradswarm 环境自检")
    print("=" * 60)

    # 1) Python 版本
    print("\n[1] Python 版本")
    py = sys.version_info
    py_ok = py >= (3, 10)
    print(f"  {sys.version.split()[0]}　{'✓ 满足 >=3.10' if py_ok else '✗ 需要 >=3.10'}")
    if not py_ok:
        problems.append("Python 版本低于 3.10")

    # 2) 必需依赖
    print("\n[2] 必需依赖")
    required = {
        "pydantic": "pydantic",
        "pyyaml": "yaml",
        "jinja2": "jinja2",
        "requests": "requests",
        "matplotlib": "matplotlib",
        "python-docx": "docx",
    }
    importlib_metadata = None
    try:
        import importlib.metadata as im
        importlib_metadata = im
    except ImportError:
        pass
    for pkg, mod_name in required.items():
        try:
            m = importlib.import_module(mod_name)
            ver = getattr(m, "__version__", "?")
            if importlib_metadata:
                try:
                    ver = importlib_metadata.version(pkg)
                except importlib_metadata.PackageNotFoundError:
                    pass
            print(f"  {pkg:<14} {ver}　✓")
        except ImportError:
            print(f"  {pkg:<14} 未安装　✗")
            problems.append(f"缺少依赖 {pkg}")

    # 3) 可选工具
    print("\n[3] 可选工具")
    for tool, note in (("pandoc", "可选，DOCX 备用转换"), ("xelatex", "可选，LaTeX 编译"),
                        ("docker", "可选，容器沙箱")):
        path = shutil.which(tool)
        if path:
            print(f"  {tool:<10} {path}　✓（{note}）")
        else:
            print(f"  {tool:<10} 未安装　—（{note}）")
    sandbox = "docker" if shutil.which("docker") else "subprocess"
    print(f"  沙箱模式：{sandbox}" + ("" if sandbox == "subprocess" else "") +
          ("（subprocess 模式，本机够用）" if sandbox == "subprocess" else ""))

    # 4) 配置文件
    print("\n[4] 配置文件")
    models_cfg: dict[str, Any] = {}
    models_file = ROOT / "config" / "models.yaml"
    try:
        import yaml
        models_cfg = yaml.safe_load(models_file.read_text(encoding="utf-8")) or {}
        print(f"  models.yaml　✓（{len(models_cfg.get('profiles', {}))} 个模型档）")
    except Exception as exc:  # noqa: BLE001
        print(f"  models.yaml　✗ 解析失败：{exc}")
        problems.append("models.yaml 解析失败")

    topic_file = ROOT / DEFAULT_TOPIC
    if topic_file.exists():
        print(f"  题目文件 {DEFAULT_TOPIC}　✓")
        try:
            topic_yaml = yaml.safe_load(topic_file.read_text(encoding="utf-8")) or {}
            tpl = topic_yaml.get("school_template", "generic")
            style = topic_yaml.get("citation_style", "gbt7714")
            tpl_dir = ROOT / "templates" / "thesis" / tpl
            cite_file = ROOT / "templates" / "citations" / f"{style}.yaml"
            print(f"  论文模板 templates/thesis/{tpl}　{'✓' if tpl_dir.exists() else '✗ 缺失'}")
            print(f"  引用格式 templates/citations/{style}.yaml　{'✓' if cite_file.exists() else '✗ 缺失（集成轮补齐）'}")
        except Exception as exc:  # noqa: BLE001
            print(f"  题目解析失败：{exc}")
    else:
        print(f"  题目文件 {DEFAULT_TOPIC}　✗ 缺失")
        problems.append("默认题目文件缺失")

    # 5) 目录可写
    print("\n[5] 目录可写")
    runs_dir = ROOT / "runs"
    try:
        runs_dir.mkdir(parents=True, exist_ok=True)
        probe = runs_dir / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        print(f"  {runs_dir}　✓ 可写")
    except OSError as exc:
        print(f"  {runs_dir}　✗ 不可写：{exc}")
        problems.append("runs 目录不可写")

    # 6) 模型密钥（只显示是否配置，绝不打印值）
    print("\n[6] 模型端点密钥（只显示已配置 / 未配置）")
    for pname, prof in models_cfg.get("profiles", {}).items():
        if prof.get("is_mock"):
            print(f"  {pname:<14} mock　无需密钥")
            continue
        tiers = prof.get("tiers", {})
        main_tier = tiers.get("main", {})
        key_env = main_tier.get("api_key_env")
        model = main_tier.get("model_default", "?")
        if not key_env:
            print(f"  {pname:<14} {model}　无密钥变量声明")
            continue
        val = _env_lookup(key_env, dotenv)
        default_key = main_tier.get("api_key_default")
        configured = bool(val) or bool(default_key)
        state = "已配置" if configured else "未配置"
        print(f"  {pname:<14} {model}　{state}（变量 {key_env}）")

    # 结论
    print("\n结论：")
    if not problems:
        print("  ✓ 当前环境可以跑 mock（0 元，不需要任何 API key）。")
        live_missing: list[str] = []
        for pname, prof in models_cfg.get("profiles", {}).items():
            if prof.get("is_mock"):
                continue
            tier = prof.get("tiers", {}).get("main", {})
            key_env = tier.get("api_key_env")
            if key_env and not _env_lookup(key_env, dotenv) and not tier.get("api_key_default"):
                live_missing.append(f"{key_env}（{pname}）")
        if live_missing:
            print("  跑 live 还需在 .env 任选其一填写：" + "、".join(sorted(set(live_missing))))
        return OK
    for p in problems:
        print(f"  ✗ {p}")
    return BLOCKER


# --------------------------------------------------------------------------- #
# 入口
# --------------------------------------------------------------------------- #
def cmd_literature(args: argparse.Namespace) -> int:
    lit = _require("gradswarm.knowledge.literature")
    sources = [s.strip() for s in args.source.split(",") if s.strip()]
    out = lit.search_literature(args.query, sources=sources, max_results=args.limit)
    results = out["results"]

    if getattr(args, "json", False):
        print(json.dumps({"query": args.query, "results": results, "errors": out["errors"]},
                         ensure_ascii=False, indent=2))
    else:
        if not results:
            print("[文献] 未检索到结果；各源可能被限流，见下方降级说明。本地白名单 references.yaml 仍可用。")
        for i, c in enumerate(results, 1):
            authors = "、".join(c["authors"][:3]) or "佚名"
            year = c["year"] or "年份不详"
            print(f"{i}. {c['title']}")
            print(f"   {authors}（{year}）· {c['venue'] or '未知来源'}")
            if c["doi"]:
                print(f"   DOI: {c['doi']}")
            if c["url"]:
                print(f"   URL: {c['url']}")
        for name, err in out["errors"].items():
            print(f"[降级] {name}: {err}")

    # 可选：把检索到的真实文献写入某次运行的 thesis.citations
    if getattr(args, "save", False):
        run_dir = _resolve_run_dir(args.run_dir)
        _require_project(run_dir)
        store_mod = _require("gradswarm.core.store")
        store = store_mod.ProjectStore.load(run_dir)
        project = store.project
        existing = {c.id for c in project.thesis.citations}
        n = len(project.thesis.citations)
        added = 0
        for c in results:
            n += 1
            cid = f"CT{n}"
            while cid in existing:
                n += 1
                cid = f"CT{n}"
            existing.add(cid)
            project.thesis.citations.append(Citation(id=cid, **c))
            added += 1
        store.save()
        print(f"[文献] 已把 {added} 条真实文献写入 {run_dir / 'project.json'}（thesis.citations）。")
    return OK


HANDLERS = {
    "init": cmd_init,
    "plan": cmd_plan,
    "build": cmd_build,
    "run": cmd_run,
    "write": cmd_write,
    "review": cmd_review,
    "defend": cmd_defend,
    "all": cmd_all,
    "auto": cmd_auto,
    "batch": cmd_batch,
    "export": cmd_export,
    "verify": cmd_verify,
    "status": cmd_status,
    "literature": cmd_literature,
    "doctor": cmd_doctor,
}


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = HANDLERS[args.command]
    try:
        return handler(args)
    except ConfigError as exc:
        print(f"[用法错误] {exc}", file=sys.stderr)
        if getattr(args, "debug", False):
            traceback.print_exc()
        return USAGE
    except GradswarmError as exc:
        print(f"[环境/模块错误] {exc}", file=sys.stderr)
        if getattr(args, "debug", False):
            traceback.print_exc()
        return USAGE
    except SystemExit:
        raise
    except BrokenPipeError:  # `... | head` 之类的截断：正常退出，不要吓人
        try:
            sys.stdout.close()
        except Exception:  # noqa: BLE001
            pass
        return OK
    except Exception as exc:  # noqa: BLE001 - 顶层兜底，不甩裸堆栈给小白用户
        print(f"[未预期错误] {exc}", file=sys.stderr)
        if getattr(args, "debug", False):
            traceback.print_exc()
        else:
            print("加 --debug 可查看完整堆栈。", file=sys.stderr)
        return USAGE


if __name__ == "__main__":
    sys.exit(main())
