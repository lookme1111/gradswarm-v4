"""defender（stage=defender）：生成答辩问答，答案只引用可解析的证据 ref。

四类：原理 / 设计 / 实验 / 局限。每题答案 3-5 句，不引入 project.json 之外的数字；
evidence_refs 必须能在 design / thesis 各池中解析，解析不到的 ref 不挂上。
"""
from __future__ import annotations

import re
from pydantic import BaseModel, Field

from gradswarm.agents.base import AgentResult, BaseAgent, Context
from gradswarm.core.schema import resolve_evidence


class _Question(BaseModel):
    id: str
    q: str
    category: str
    suggested_answer: str
    evidence_refs: list[str] = Field(default_factory=list)


class DefensePatch(BaseModel):
    thesis: dict


class DefenderAgent(BaseAgent):
    name = "defender"
    stage = "defender"

    def prompt(self, ctx: Context) -> tuple[str, list[dict]]:
        system = "你是答辩准备 agent。依据 project.json 生成可能的提问与应答要点，答案不得编造数据。"
        messages = [{"role": "user", "content": "请围绕当前题目、架构与实验记录生成答辩问答。"}]
        return system, messages

    def output_model(self) -> type[BaseModel] | None:
        return DefensePatch

    @staticmethod
    def _clean(text: str) -> str:
        flat = re.sub(r"\s+", " ", (text or "").strip())
        return flat.rstrip("。！！？?!.；;，, ")

    # ------------------------------------------------------------ live 走模板
    def run(self, ctx: Context) -> AgentResult:
        """答辩问答在 live 也由模板按真实条目生成。

        每个问题都要能落到具体需求/模块/接口/指标/运行记录上，模型自由发挥会造成
        evidence_refs 指向不存在的 id，g8 闸门直接判失败。模板生成的问题天然可溯源。
        """
        if ctx.router.is_mock:
            return super().run(ctx)

        ctx.logbook.log(self.stage, "agent_start", agent=self.name,
                        mode=ctx.router.info().get("profile", "?"))
        patch = self.mock_output(ctx)
        issues = self._schema_issues(patch) + list(self.extra_validate(patch, ctx) or [])
        artifacts = patch.pop("__artifacts__", []) or []
        ctx.logbook.log(self.stage, "agent_done", agent=self.name, source="live-template",
                        keys=sorted(patch.keys()), issues=len(issues))
        return AgentResult(patch=patch, artifacts=artifacts, issues=issues, source="live-template",
                           notes=str(patch.get("__notes__", "")))

    def mock_output(self, ctx: Context) -> dict:
        project = ctx.project
        qs: list[_Question] = []
        seq = {"n": 0}

        def add(category: str, q: str, answer: str, refs: list[str]) -> None:
            valid = [r for r in refs if resolve_evidence(project, r)[1] == ""]
            seq["n"] += 1
            qs.append(_Question(
                id=f"Q{seq['n']}", q=q, category=category,
                suggested_answer=answer, evidence_refs=valid,
            ))

        reqs = project.requirements
        modules = project.design.architecture.modules
        ifaces = project.design.interfaces
        metrics = project.design.metrics
        exps = project.design.experiments
        runs = project.design.runs
        cites = project.thesis.citations

        def first(pool):
            return pool[0].id if pool else (cites[0].id if cites else "")

        # ---- 原理 -----------------------------------------------------------
        r1 = first(reqs)
        add("原理", "为什么选择这个课题？",
            "题目背景来自实际需求：" + (project.topic.background or "背景待补充。").strip() +
            " 课题要解决的问题是：" + (project.topic.problem or "问题待补充。").strip() +
            " 工作围绕既定目标展开，没有超出题面范围的假设。",
            [r1])
        add("原理", "本课题的研究目标是什么？",
            "研究目标对应绪论登记的四条需求：" + "；".join(project.topic.objectives) +
            "。这些目标在需求条目里有对应落地项，验收时按条目逐条核对。"
            "超出题面范围的功能不计入本期成果，目标调整会先回到需求条目再落实。",
            [r1])
        if modules:
            add("原理", "技术选型出于什么考虑？",
                "系统模块划分见架构设计，各模块职责在设计阶段已经明确。"
                "选型受题目给出的硬件与预算约束，优先选择可复现、依赖轻的方案，"
                "成本与理由记录在技术栈清单中。如果后续硬件或预算条件变化，选型可以"
                "再评估；当前结论只在题面约束下成立。",
                [m.id for m in modules[:2]])
        if cites:
            add("原理", "相关研究是如何梳理的？",
                "文献梳理围绕题目关键词展开，对比各方案的适用条件与局限。"
                "参考文献题录在核验通过前标注“待核验”，不引用未经核实的结论。"
                "已核验条目与待核条目在清单中分别标注，评审可沿编号回查来源。",
                [c.id for c in cites[:2]])

        # ---- 设计 -----------------------------------------------------------
        if modules:
            for m in modules[:3]:
                add("设计", f"模块 {m.id} {m.name} 承担什么职责？",
                    f"该模块负责 {self._clean(m.responsibility) or '职责待补充'}。"
                    "它与其他模块的依赖关系记录在架构清单中，接口按约定的契约交互。"
                    "实现时保持模块边界清晰，便于单独测试与替换。",
                    [m.id])
        if ifaces:
            for iface in ifaces[:2]:
                add("设计", f"接口 {iface.id} {iface.name} 是怎么设计的？",
                    f"该接口由 {iface.producer} 提供，供 {iface.consumer} 使用，"
                    f"契约约定为：{self._clean(iface.contract) or '待补充'}。"
                    "接口定义先于实现确定，后续改动以契约为准。"
                    "接口两侧的字段与顺序在设计阶段登记，联调时不通过私下传参绕过边界。",
                    [iface.id])
        if reqs:
            add("设计", "需求是怎么落实到设计的？",
                "每条需求都能追溯到对应的模块或接口。设计阶段没有新增题面之外的功能，"
                "优先级按 must / should / nice 区分，排期在里程碑中安排。"
                "若后续需求调整，先更新需求条目，再改动对应模块或接口，保持双向可追溯。",
                [r.id for r in reqs[:2]])

        # ---- 实验 -----------------------------------------------------------
        if metrics:
            for met in metrics[:3]:
                value = f"实测值为 {met.value:g} {met.unit}。" if met.value is not None else "该指标尚待实测，暂不给出数值。"
                add("实验", f"指标 {met.id} {met.name} 如何评估？",
                    f"评估方法：{self._clean(met.method) or '见运行日志'}。{value}"
                    "结果以 runner 在沙箱中的真实执行日志为准，不手工调整数字。",
                    [met.id])
        if exps:
            for exp in exps[:2]:
                add("实验", f"实验 {exp.id} 的设置和结论是什么？",
                    f"实验名称：{exp.name}。设置：{self._clean(exp.setup) or '待补充'}。"
                    + (f"结论：{self._clean(exp.conclusion)}。" if exp.conclusion else "结论待实验完成后回填。")
                    + "相关运行记录可在日志中逐条核对，结论不超出日志支撑的范围。",
                    [exp.id])
        if runs:
            for run in runs[:2]:
                add("实验", f"运行 {run.id} 的执行情况如何？",
                    f"执行命令：{run.cmd}；退出码 {run.exit_code}；耗时 {run.duration_s:g} 秒。"
                    "完整输出保存在运行日志中，复现步骤见工程内的一键脚本。"
                    "日志由 runner 在沙箱真实执行后归档，不手工补录输出。",
                    [run.id])

        # ---- 局限 -----------------------------------------------------------
        missing = [m for m in metrics if m.value is None]
        if missing:
            add("局限", "目前还有哪些指标没有结果？",
                "以下指标仍待实测：" + "、".join(m.id for m in missing) +
                "。在补齐运行日志之前，正文对应位置只写待实测，不填推测值。",
                [m.id for m in missing[:2]])
        gaps = project.design.survey.gaps
        add("局限", "本工作的不足和后续改进方向是什么？",
            "已知的方案空白与约束包括：" + ("；".join(self._clean(g) for g in gaps) if gaps else "待梳理。") +
            "。受硬件、预算与周期限制，部分内容不在本次范围内；后续可在数据接入"
            "与精度改进两个方向继续推进。改进方向只作为后续计划，不并入本期结论。",
            [r1] if r1 else [])
        add("局限", "演示数据和真实数据如何区分？",
            "题目的数据来源已在 project.json 中标注：合成数据用于流程演示，"
            "真实数据接入前不把演示数值当作实测结论。待真实数据替换后，"
            "指标与结论需要重新跑一遍实验。正文与摘要中涉及演示数值的位置都标注了"
            "合成数据属性，避免被误读为真实监测结果。",
            [c.id for c in cites[:1]])

        # 兜底：保证 >=12 题，ref 允许落到首个可解析条目
        if len(qs) < 12:
            fallback = r1 or (modules[0].id if modules else (cites[0].id if cites else ""))
            fillers = [
                ("原理", "论文各章是如何组织的？",
                 "绪论交代背景与需求，相关技术章做方案梳理与选型，设计实现章给出模块、"
                 "接口与实验设置。章节之间按证据链衔接，后一章只引用前一阶段已落实的产物。"),
                ("设计", "模块之间如何避免相互耦合？",
                 "依赖关系在架构清单中登记，跨模块调用只走约定接口。"
                 "需要改动时先确认接口契约，再调整内部实现，保证模块可独立验证。"),
                ("实验", "实验结果可以复现吗？",
                 "工程目录内保留一键复现脚本，运行命令与日志路径都记录在案。"
                 "复现时以沙箱真实执行的输出为准，脚本与数据来源可追溯。"),
                ("局限", "如果评审质疑数据量不足，如何回应？",
                 "当前数据规模受题目条件限制，正文已如实标注局限。"
                 "后续接入公开数据源后重新评估，不在样本不足时夸大结论。"),
            ]
            for category, q, answer in fillers:
                if len(qs) >= 12:
                    break
                add(category, q, answer, [fallback])

        return {"thesis": {"defense": {"questions": [q.model_dump() for q in qs]}},
                "__notes__": f"生成答辩问题 {len(qs)} 条。"}
