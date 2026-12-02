#!/usr/bin/env python3
"""从指定阶段续跑（避免重跑已完成阶段、重复花 API），带网络抖动重试。"""
import argparse
import sys
import time

from gradswarm.cli import _build_agents, _resolve_run_dir
from gradswarm.core import config as cfg
from gradswarm.core import logbook as logbook_mod
from gradswarm.core import orchestrator as orch_mod
from gradswarm.core import router as router_mod
from gradswarm.core import store as store_mod
from gradswarm.exec import sandbox as sandbox_mod

ALL_STAGES = ["scope", "survey", "architect", "builder", "runner",
              "writer", "reviewer", "defender"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--from-stage", required=True)
    ap.add_argument("--profile", default="openai_any")
    args = ap.parse_args()

    run_dir = _resolve_run_dir(args.run_dir)
    root = cfg.ROOT
    env = cfg.load_env()
    models_cfg = cfg.load_models_cfg()
    store = store_mod.ProjectStore.load(run_dir)
    router = router_mod.ModelRouter(models_cfg, args.profile)
    logbook = logbook_mod.Logbook(run_dir)
    sandbox = sandbox_mod.Sandbox(run_dir, mode=env.get("GRADSWARM_SANDBOX", "auto"))
    profile_cfg = cfg.load_profile_cfg(root)
    agents = _build_agents()
    orch = orch_mod.Orchestrator(store, router, profile_cfg, logbook, agents)

    start = ALL_STAGES.index(args.from_stage)
    for stage in ALL_STAGES[start:]:
        outcome = None
        for attempt in range(3):
            try:
                print(f"[run] 阶段 {stage}（尝试 {attempt + 1}）", flush=True)
                outcome = orch.run_stage(stage)
                break
            except Exception as exc:  # 网络抖动等：等待后整体重试
                print(f"[重试] {stage} 异常：{str(exc)[:160]}", flush=True)
                time.sleep(5 * (attempt + 1))
        if outcome is None:
            print(f"[终止] {stage} 三次尝试均失败")
            return 1
        if outcome.get("status") != "pass":
            print(f"[卡点] {stage} 未过：{outcome.get('issues')}")
            return 1
        print(f"[完成] 阶段 {stage}", flush=True)
    print("[全部完成]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
