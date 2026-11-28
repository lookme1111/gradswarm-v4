"""Orchestrator：按 STAGES 顺序驱动 agent，过闸门，落 meta。

单 stage 流程：取 agent -> agent.run(ctx) -> 校验（agent issues + 闸门）->
失败且 round<2 时把 issues 写进 ``ctx.profile['rework_issues']`` 重跑该 agent
（重跑前重新读取 project 状态）-> apply_patch + 登记 artifacts ->
写 meta.gates -> save -> logbook。闸门最终 fail 时停止后续 stage。
"""
from __future__ import annotations

from typing import Any

from gradswarm.agents.base import Context
from gradswarm.core.errors import GradswarmError
from gradswarm.core.gates import check
from gradswarm.core.schema import GateState
from gradswarm.core.store import ProjectStore

STAGES: list[str] = [
    "scope",
    "survey",
    "architect",
    "builder",
    "runner",
    "writer",
    "reviewer",
    "defender",
]

MAX_ROUNDS = 2


class Orchestrator:
    """编排 8 个 stage；agents 为 ``{stage_name: agent}`` 字典（鸭子类型即可）。"""

    def __init__(
        self,
        store: ProjectStore,
        router: Any,
        profile_cfg: dict[str, Any],
        logbook: Any,
        agents: dict[str, Any],
    ):
        self.store = store
        self.router = router
        self.profile_cfg = dict(profile_cfg or {})
        self.logbook = logbook
        self.agents = dict(agents or {})
        self._outcomes: dict[str, dict[str, Any]] = {}

    # ------------------------------------------------------------------ internal
    def _build_context(self, rework_issues: list[str] | None) -> Context:
        profile = dict(self.profile_cfg)
        if rework_issues:
            profile["rework_issues"] = rework_issues
        return Context(
            store=self.store,
            router=self.router,
            profile=profile,
            run_dir=self.store.root,
            logbook=self.logbook,
            sandbox=None,
        )

    def _record_gate(self, stage: str, status: str, issues: list[str], rounds: int) -> None:
        self.store.project.meta.gates[stage] = GateState(
            status=status, issues=issues, rounds=rounds
        )
        if status == "pass" and stage not in self.store.project.meta.stages_done:
            self.store.project.meta.stages_done.append(stage)
        if status == "pass":
            done = all(s in self.store.project.meta.stages_done for s in STAGES)
            self.store.project.meta.stage = "done" if done else stage

    # -------------------------------------------------------------------- public
    def run_stage(self, stage: str) -> dict[str, Any]:
        """跑单个 stage，返回 ``{stage,status,issues,rounds,artifacts[]}``（可 JSON 序列化）。"""
        agent = self.agents.get(stage)
        if agent is None:
            raise GradswarmError(
                f"stage '{stage}' 未注册 agent；已注册：{sorted(self.agents.keys())}。"
                f"请在编排 agents 字典里补上 {stage} 对应的 agent 后再跑。"
            )

        issues: list[str] = []
        artifacts_out: list[dict[str, Any]] = []
        rework: list[str] = []
        rounds = 0

        for round_no in range(1, MAX_ROUNDS + 1):
            rounds = round_no
            ctx = self._build_context(rework if round_no > 1 else None)
            result = agent.run(ctx)

            patch: dict[str, Any] = dict(getattr(result, "patch", {}) or {})
            arts: list[Any] = list(getattr(result, "artifacts", []) or [])
            issues = list(getattr(result, "issues", []) or [])

            self.store.apply_patch(stage, patch)
            if arts:
                registered = self.store.add_artifacts(arts)
                artifacts_out = [a.model_dump(mode="json") for a in registered]

            gate_issues = check(stage, self.store.project, root=self.store.root)
            issues.extend(g.message for g in gate_issues)

            if not issues:
                break
            if round_no < MAX_ROUNDS:
                rework = issues
                self.logbook.log(stage, "rework", round=round_no, issues=len(issues))

        status = "pass" if not issues else "fail"
        self._record_gate(stage, status, issues, rounds)
        self.store.save()
        self.logbook.log(stage, f"stage_{status}", rounds=rounds, issues=len(issues))

        outcome: dict[str, Any] = {
            "stage": stage,
            "status": status,
            "issues": issues,
            "rounds": rounds,
            "artifacts": artifacts_out,
        }
        self._outcomes[stage] = outcome
        return outcome

    def run(self, upto: str | None = None) -> dict[str, Any]:
        """顺跑全部 stage（或到 ``upto`` 为止）；任一闸门 fail 即停止后续 stage。"""
        seq = STAGES
        if upto is not None:
            if upto not in STAGES:
                raise GradswarmError(f"未知 stage '{upto}'；可选：{STAGES}。")
            seq = STAGES[: STAGES.index(upto) + 1]

        blocked_at: str | None = None
        for stage in seq:
            outcome = self.run_stage(stage)
            if outcome["status"] != "pass":
                blocked_at = stage
                break

        if blocked_at is None:
            self.store.project.meta.stage = "done"
            self.store.save()
            self.logbook.log("orchestrator", "all_done", stages=len(seq))
        else:
            self.store.project.meta.stage = f"blocked:{blocked_at}"
            self.store.save()
            self.logbook.log("orchestrator", "blocked", blocked_at=blocked_at)

        return {
            "status": "fail" if blocked_at is not None else "done",
            "blocked_at": blocked_at,
            "stages": self._outcomes,
        }

    def status(self) -> dict[str, Any]:
        """当前运行状态快照（可 JSON 序列化）。"""
        project = self.store.project
        return {
            "stage": project.meta.stage,
            "stages_done": list(project.meta.stages_done),
            "gates": {
                name: state.model_dump(mode="json") for name, state in project.meta.gates.items()
            },
            "outcomes": self._outcomes,
        }
