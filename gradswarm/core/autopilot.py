"""AutoPilot：无人值守的"生成→评审→修复"闭环驱动器。

它替代人工反复检查、反复修改的过程：
- 每个阶段循环执行 agent，再用 quality.audit 按学位标准评审；
- 发现不合格项就把可执行修复指令通过 profile.rework_issues 反馈给 agent 重跑；
- 直到该阶段合格，或达到 config/quality.yaml 设定的最大轮次；
- 全部阶段结束后再做一次整体最终审计并产出质量报告。

与 core/orchestrator 的关系：orchestrator 保留低阈值阶段闸门（向后兼容），
AutoPilot 走高标准合格评审并支持多轮自动修复，是 `gradswarm auto` 的执行内核。
"""
from __future__ import annotations

from typing import Any

from gradswarm.agents.base import Context
from gradswarm.core.errors import GradswarmError
from gradswarm.core.quality import (
    Finding,
    audit,
    load_quality,
    to_rework_messages,
)
from gradswarm.core.schema import GateState
from gradswarm.core.store import ProjectStore

STAGES: list[str] = [
    "scope", "survey", "architect", "builder", "runner",
    "writer", "reviewer", "defender",
]


class AutoPilot:
    """驱动单个 run 自动收敛到合格标准。"""

    def __init__(
        self,
        store: ProjectStore,
        router: Any,
        profile_cfg: dict[str, Any],
        logbook: Any,
        agents: dict[str, Any],
        quality: dict[str, Any] | None = None,
    ) -> None:
        self.store = store
        self.router = router
        self.profile_cfg = dict(profile_cfg or {})
        self.logbook = logbook
        self.agents = dict(agents or {})
        self.quality = quality or load_quality()
        self.max_rounds = int(self.quality["autopilot"]["max_rounds"])
        self.fail_on_exhaust = bool(self.quality["autopilot"]["fail_on_exhaust"])
        self.report: dict[str, Any] = {"stages": {}, "final": {}}

    # ------------------------------------------------------------------ internal
    def _context(self, rework: list[str] | None) -> Context:
        profile = dict(self.profile_cfg)
        if rework:
            profile["rework_issues"] = rework
        return Context(
            store=self.store,
            router=self.router,
            profile=profile,
            run_dir=self.store.root,
            logbook=self.logbook,
            sandbox=None,
        )

    def _record(self, stage: str, status: str, issues: list[str], rounds: int) -> None:
        self.store.project.meta.gates[stage] = GateState(
            status=status, issues=issues, rounds=rounds
        )
        if status == "pass":
            if stage not in self.store.project.meta.stages_done:
                self.store.project.meta.stages_done.append(stage)

    # -------------------------------------------------------------------- public
    def run_stage(self, stage: str) -> dict[str, Any]:
        """阶段内自动闭环，返回该阶段结果与每轮修复轨迹。"""
        agent = self.agents.get(stage)
        if agent is None:
            raise GradswarmError(
                f"阶段 '{stage}' 未注册 agent；已注册：{sorted(self.agents.keys())}。"
            )

        rework: list[str] = []
        rounds_log: list[dict[str, Any]] = []
        final_findings: list[Finding] = []
        status = "fail"

        for round_no in range(1, self.max_rounds + 1):
            ctx = self._context(rework if round_no > 1 else None)
            result = agent.run(ctx)

            patch = dict(getattr(result, "patch", {}) or {})
            arts = list(getattr(result, "artifacts", []) or [])
            self.store.apply_patch(stage, patch)
            if arts:
                self.store.add_artifacts(arts)

            findings = audit(self.store.project, stage=stage, quality=self.quality)
            final_findings = findings
            messages = to_rework_messages(findings)
            rounds_log.append({
                "round": round_no,
                "findings": [f.__dict__ for f in findings],
            })
            self.logbook.log(
                stage, "autopilot_round", round=round_no, findings=len(findings)
            )

            if not findings:
                status = "pass"
                break
            rework = messages

        issues = to_rework_messages(final_findings)
        if status != "pass" and not self.fail_on_exhaust:
            # 达到上限但配置为宽容放行：降级为带警告通过
            status = "pass_warn"

        self._record(stage, "pass" if status != "fail" else "fail", issues, len(rounds_log))
        self.store.save()
        outcome = {
            "stage": stage,
            "status": status,
            "rounds": len(rounds_log),
            "open_issues": issues,
            "trace": rounds_log,
        }
        self.report["stages"][stage] = outcome
        return outcome

    def run(self) -> dict[str, Any]:
        """顺跑全部阶段并做最终整体审计；任一阶段失败即停止。"""
        blocked: str | None = None
        for stage in STAGES:
            outcome = self.run_stage(stage)
            if outcome["status"] == "fail":
                blocked = stage
                break

        final_findings: list[Finding] = []
        if blocked is None and self.quality["autopilot"].get("final_audit", True):
            final_findings = audit(self.store.project, quality=self.quality)

        if blocked is None:
            self.store.project.meta.stage = (
                "done" if not final_findings else "done_warn"
            )
            overall = "pass" if not final_findings else "pass_warn"
        else:
            self.store.project.meta.stage = f"blocked:{blocked}"
            overall = "fail"

        self.store.save()
        self.report["final"] = {
            "overall": overall,
            "blocked_at": blocked,
            "open_findings": to_rework_messages(final_findings),
        }
        self.logbook.log("autopilot", "finished", overall=overall, blocked=blocked,
                         final_findings=len(final_findings))
        return self.report
