"""writer（stage=writer）：只读 ``project.json``，生成论文前三章、摘要与证据链。

硬约束：
- 正文只写 ``{{claim:Cx}}`` 标记，不自带“〔见 …〕”脚标；脚标由渲染器统一生成；
- metrics.value 为空就写“待实测（TODO-待填）”，绝不编数字；
- 落盘的 chapterN.md 是清洗后人读副本（标记已替换成脚标），带标记源文留在
  project.json 的 chapter.body 中供溯源；可交稿版是 export 产出的
  artifacts/thesis/thesis.{md,tex,docx}；
- 不写 ``meta``，不反向改 design 数据。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from gradswarm.agents.base import AgentResult, BaseAgent, Context, brief
from gradswarm.core.schema import Project
from gradswarm.render.common import replace_markers
from gradswarm.verify.traceability import _count_words

# 禁用的模板腔/宣传词（reviewer 同步使用）
BANNED_WORDS = ["首先", "其次", "最后", "综上所述", "赋能", "闭环", "抓手"]

_KIND = {
    "R": "requirement", "M": "module", "IF": "interface",
    "MET": "metric", "EXP": "experiment", "RUN": "run",
    "ART": "artifact", "CT": "citation",
}

# 模型常自造证据类型（objective / component / test…），合并补丁时会撞 schema 的枚举。
# 这里先按别名归一，再按 ref 前缀与真实 id 兜底，实在对不上就丢该条 claim（不造假）。
_KIND_ALIAS = {
    "objective": "requirement", "objectives": "requirement", "goal": "requirement",
    "goals": "requirement", "req": "requirement", "requirement": "requirement",
    "requirements": "requirement", "input": "requirement",
    "module": "module", "modules": "module", "component": "module",
    "components": "module", "architecture": "module", "arch": "module",
    "interface": "interface", "interfaces": "interface", "api": "interface",
    "endpoint": "interface", "endpoints": "interface",
    "metric": "metric", "metrics": "metric", "measure": "metric",
    "measurement": "metric", "result": "metric", "results": "metric",
    "experiment": "experiment", "experiments": "experiment", "test": "experiment",
    "tests": "experiment", "evaluation": "experiment",
    "run": "run", "runs": "run", "log": "run", "execution": "run", "command": "run",
    "artifact": "artifact", "artifacts": "artifact", "file": "artifact",
    "files": "artifact", "code": "artifact", "doc": "artifact", "docs": "artifact",
    "screenshot": "artifact", "dataset": "artifact", "output": "artifact",
    "citation": "citation", "citations": "citation", "reference": "citation",
    "references": "citation", "ref": "citation", "paper": "citation",
}


class _Evidence(BaseModel):
    kind: str
    ref: str


class _Claim(BaseModel):
    id: str
    chapter: str
    text: str
    evidence: _Evidence


class _Chapter(BaseModel):
    no: str
    title: str
    status: str = "draft"
    file: str
    words: int
    claims: list[str] = Field(default_factory=list)
    body: str = ""


class _Section(BaseModel):
    no: str
    title: str
    points: list[str] = Field(default_factory=list)


class _Outline(BaseModel):
    no: str
    title: str
    sections: list[_Section] = Field(default_factory=list)


class _Citation(BaseModel):
    id: str
    raw: str = ""
    title: str = ""
    authors: list[str] = Field(default_factory=list)
    venue: str = ""
    year: int | None = None
    doi: str = ""
    url: str = ""
    exists: bool | None = None
    verified_by: str = "none"
    checked_at: str | None = None


class _ThesisBody(BaseModel):
    abstract: str = ""
    abstract_en: str = ""
    keywords: list[str] = Field(default_factory=list)
    outline: list[_Outline]
    chapters: list[_Chapter]
    claims: list[_Claim]
    citations: list[_Citation]


class WriterPatch(BaseModel):
    thesis: _ThesisBody


class WriterAgent(BaseAgent):
    name = "writer"
    stage = "writer"

    def prompt(self, ctx: Context) -> tuple[str, list[dict]]:
        system = (
            "你是本科毕业论文写作 agent。只能依据 project.json 中已有的需求、架构、"
            "指标、实验与运行日志写作；任何没有来源的数字一律写“待实测（TODO-待填）”，"
            "禁止编造实验结果和文献。每个事实句末挂 {{claim:Cx}} 标记，不要自己写脚标。"
        )
        messages = [
            {"role": "user", "content": "项目摘要：" + __import__("json").dumps(
                brief(ctx.project), ensure_ascii=False)},
        ]
        return system, messages

    def output_model(self) -> type[BaseModel] | None:
        return WriterPatch

    # ------------------------------------------------------------------ mock
    def mock_output(self, ctx: Context) -> dict:
        project = ctx.project
        claims: list[_Claim] = []
        registry: dict[str, str] = {}
        counter = {"n": 0}

        def register(chapter: str, text: str, ref: str) -> str:
            counter["n"] += 1
            cid = f"C{counter['n']}"
            prefix = "".join(ch for ch in ref if ch.isalpha()).upper()
            claims.append(_Claim(
                id=cid, chapter=chapter, text=text,
                evidence=_Evidence(kind=_KIND.get(prefix, "artifact"), ref=ref),
            ))
            registry[ref] = cid
            return cid

        # 先把可引用事实全部登记，正文与摘要共用同一批 claim
        for req in project.requirements:
            register("1", req.text, req.id)
        for cite in project.thesis.citations:
            register("2", f"参考文献 {cite.id}", cite.id)
        for mod in project.design.architecture.modules:
            register("3", f"模块 {mod.id} {mod.name}", mod.id)
        for iface in project.design.interfaces:
            register("3", f"接口 {iface.id} {iface.name}", iface.id)
        for exp in project.design.experiments:
            register("3", f"实验 {exp.id}", exp.id)
        for metric in project.design.metrics:
            register("3", f"指标 {metric.id} {metric.name}", metric.id)
        for run in project.design.runs:
            register("3", f"运行 {run.id}", run.id)
        for art in project.design.artifacts:
            if getattr(art, "kind", "") == "screenshot":
                register("3", f"运行截图 {art.id}（{Path(art.path).name}）", art.id)

        def cid(ref: str) -> str:
            return registry.get(ref, "")

        ch1 = self._chapter1(project, cid)
        ch2 = self._chapter2(project, cid)
        ch3, ch3_claims = self._chapter3(project, cid)
        abstract, abstract_en = self._abstract(project, cid)

        chapters = [
            _Chapter(no="1", title="绪论", file="thesis/chapter1.md",
                     words=_count_words(ch1), claims=self._claims_for(ch1), body=ch1),
            _Chapter(no="2", title="相关技术与需求分析", file="thesis/chapter2.md",
                     words=_count_words(ch2), claims=self._claims_for(ch2), body=ch2),
            _Chapter(no="3", title="系统设计与实现", file="thesis/chapter3.md",
                     words=_count_words(ch3), claims=ch3_claims, body=ch3),
        ]

        outline = self._outline(project)
        citations = self._citations(project)
        # 先挂到 project 上，清洗副本时才能解析 claim 脚标
        project.thesis.claims = claims
        project.thesis.citations = citations
        artifacts = self._write_chapter_files(ctx, project, chapters)

        return {
            "thesis": {
                "abstract": abstract,
                "abstract_en": abstract_en,
                "keywords": list(project.topic.keywords)[:6],
                "outline": [o.model_dump() for o in outline],
                "chapters": [c.model_dump() for c in chapters],
                "claims": [c.model_dump() for c in claims],
                "citations": [c.model_dump() for c in citations],
            },
            "__artifacts__": artifacts,
            "__notes__": "mock 离线生成；实验数值以 runner 真实日志为准，缺测项标 TODO-待填。",
        }

    # ------------------------------------------------ live：模板骨架 + 模型润色
    def run(self, ctx: Context) -> AgentResult:
        """live 也走模板组装，模型只润色摘要。

        让模型整篇“自由写作”会同时踩三个雷：章节数不受控、chapterN.md 落盘缺失、
        claim 编号与证据池对不上。这里把结构交给模板（章节/claim/文件都由真实
        project.json 生成），模型只在摘要这一处动笔，且必须原样保留全部 claim 标记。
        """
        if ctx.router.is_mock:
            return super().run(ctx)

        ctx.logbook.log(self.stage, "agent_start", agent=self.name,
                        mode=ctx.router.info().get("profile", "?"))
        patch = self.mock_output(ctx)
        source = "live-template"
        notes = "章节与 claim 由模板按真实 project.json 生成。"
        try:
            polished = self._polish_abstract(ctx, str(patch["thesis"].get("abstract") or ""))
            if polished:
                patch["thesis"]["abstract"] = polished
                notes += " 摘要已由模型润色，claim 标记保持不变。"
                source = "live-template/polished"
        except Exception as exc:  # noqa: BLE001 - 润色失败保留模板摘要
            ctx.logbook.log(self.stage, "writer_polish_fallback", error=str(exc)[:200])

        patch["__notes__"] = notes
        issues = self._schema_issues(patch) + list(self.extra_validate(patch, ctx) or [])
        artifacts = patch.pop("__artifacts__", []) or []
        ctx.logbook.log(self.stage, "agent_done", agent=self.name, source=source,
                        keys=sorted(patch.keys()), issues=len(issues))
        return AgentResult(patch=patch, artifacts=artifacts, issues=issues,
                           source=source, notes=notes)

    def _polish_abstract(self, ctx: Context, abstract: str) -> str:
        """让模型重写摘要，必须一字不动地保留原摘要里的所有 {{claim:Cx}} 标记。"""
        markers = re.findall(r"\{\{claim:[^}]+\}\}", abstract)
        if not abstract.strip():
            return ""
        system = (
            "你是中文学术摘要润色助手。只润色文字表达，不新增事实、不新增数字、不删除论据。"
            "原文里的 {{claim:Cxx}} 标记必须全部保留，位置可随句子调整，但一个都不能丢、不能改编号。"
            "只输出润色后的摘要正文，不要解释，不要 Markdown 标题。"
        )
        messages = [{"role": "user", "content": f"原文摘要：\n{abstract}\n\n请改写，控制在 300-420 字。"}]
        raw = (ctx.router.complete(agent=self.name, system=system, messages=messages, temperature=0.3) or "").strip()
        raw = re.sub(r"^```.*?\n|```$", "", raw).strip()
        if not raw:
            raise RuntimeError("模型返回空摘要")
        kept = re.findall(r"\{\{claim:[^}]+\}\}", raw)
        if sorted(kept) != sorted(markers):
            raise RuntimeError(f"claim 标记被改动：原文 {len(markers)} 个，返回 {len(kept)} 个")
        return raw

    # ------------------------------------------- 模型输出的 claim 归一（live 用）
    def extra_validate(self, patch: dict, ctx: Context) -> list[str]:
        """把模型自造的 evidence.kind 归一到 schema 枚举，并核对其 ref 真实存在。

        模型爱写 objective / component / test 这类类型名，合并补丁时会撞枚举直接
        整条流水线报错；而写不存在的 ref 又会让论文出现假溯源。这里两件事一起做：
        先按别名与前缀归一，再按真实 id 校验，实在对不上就丢掉该条 claim（宁缺勿假）。
        """
        thesis = patch.get("thesis") or {}
        claims = thesis.get("claims") or []
        if not claims:
            return []

        project = ctx.project
        collections: dict[str, list[str]] = {
            "requirement": [r.id for r in project.requirements],
            "module": [m.id for m in project.design.architecture.modules],
            "interface": [i.id for i in project.design.interfaces],
            "artifact": [a.id for a in project.design.artifacts],
            "metric": [m.id for m in project.design.metrics],
            "run": [r.id for r in project.design.runs],
            "experiment": [e.id for e in project.design.experiments],
            "citation": [c.id for c in project.thesis.citations],
        }

        keep: list[dict] = []
        dropped: list[str] = []
        for claim in claims:
            ev = claim.get("evidence") or {}
            kind = str(ev.get("kind") or "").strip().lower()
            ref = str(ev.get("ref") or "").strip()
            kind = _KIND_ALIAS.get(kind, kind)
            if kind not in collections:
                prefix = "".join(ch for ch in ref if ch.isalpha()).upper()
                kind = _KIND.get(prefix, "")
            if kind not in collections or ref not in collections.get(kind, []):
                hit = next((k for k, ids in collections.items() if ref in ids), "")
                kind = hit
            if not kind or ref not in collections.get(kind, []):
                dropped.append(str(claim.get("id") or ref or "?"))
                continue
            ev["kind"] = kind
            ev["ref"] = ref
            claim["evidence"] = ev
            keep.append(claim)

        if len(keep) != len(claims):
            thesis["claims"] = keep
            ctx.logbook.log(self.stage, "claims_dropped", count=len(dropped), ids=dropped[:8])
        return []

    # ----------------------------------------------------------------- 正文
    def _chapter1(self, project: Project, cid) -> str:
        t = project.topic
        parts: list[str] = []
        parts.append("## 1.1 研究背景与问题")
        bg = self._sentence(t.background) or "研究背景待补充。"
        parts.append(self._join_sentences(bg, "在这一背景下，搭一个可复现的原型并不轻松。"))
        parts.append(self._join_sentences("本课题要处理的问题是：", self._sentence(t.problem)))
        parts.append(
            "这类问题通常涉及多来源、多因素的数据，口径不一、缺失或异常值常见，直接拿来"
            "建模容易把噪声当成规律。本课题不追求复杂方案，先把数据清洗、口径对齐和可复现"
            "流程做扎实，再在实验集上检验效果。"
        )
        c = t.constraints
        hw = "、".join(dict.fromkeys(c.hardware)) or "普通笔记本"
        sw = "、".join(dict.fromkeys(c.software)) or "Python 标准库"
        parts.append(
            f"题目给出的约束：周期 {c.weeks} 周，预算 {c.budget_cny:g} 元，"
            "不采购商业数据接口或付费模型额度；运行环境为"
            f"{hw}；软件只依赖{sw}。这些约束决定方案只能走轻量、可复现的路线，"
            "依赖重或需要 GPU 的思路本期不具备落地条件。"
        )

        parts.append("## 1.2 研究目标与需求")
        req = {r.id: r.text for r in project.requirements}
        sent: list[str] = []
        functional = [r for r in project.requirements if r.type == "functional"]
        for r in functional:
            sent.append(f"{self._clean(r.text)}（{{{{claim:{cid(r.id)}}}}}）")
        nonfunctional = [r for r in project.requirements if r.type == "nonfunctional"]
        if nonfunctional:
            sent.append("非功能层面，" + "；".join(
                f"{self._clean(req[r.id])}" +
                (f"（{{{{claim:{cid(r.id)}}}}}）" if cid(r.id) else "")
                for r in nonfunctional
            ))
        parts.append("围绕上述问题，本课题要落实几件事：" + "；".join(sent) +
                     "。这些条目构成后续设计与验收的依据。")
        parts.append(
            "上述条目中，功能目标类条目属于必须落地的功能性需求，"
            "复现方式、成本、运行环境与数据标注等条目属于非功能性需求。验收时逐条对照："
            "功能条目看产物是否齐备，非功能条目看运行环境与脚本是否满足限制，"
            "不把演示效果当作性能承诺。"
        )

        parts.append("## 1.3 论文组织结构")
        parts.append("全文按问题、方案、实现的顺序展开。第 2 章梳理相关技术路线，比较各方案"
                     "的依赖、算力与可解释性，并说明选型理由；第 3 章给出模块划分、接口约定、"
                     "实验设置与初步结果。各章之间只引用已经落实的产物：绪论登记需求条目，"
                     "现状章给出方案比较，设计实现章再落到模块、接口与运行记录。工程代码、"
                     "数据与日志放在同一运行目录，正文出现的编号都能在附录溯源表中回到对应"
                     "条目；结果分析与总结展望在工程和日志齐备后补充。")
        parts.append("本章小结：课题背景与问题均来自题面，需求条目逐条登记在案，没有引入题面"
                     "之外的假设；后续章节只在已有产物的基础上推进，证据不足处留待实测。"
                     "约束条件贯穿选型与实现，任何超出预算和硬件范围的方案都不进入本期范围。")
        return self._space_cjk("\n\n".join(parts))

    def _chapter2(self, project: Project, cid) -> str:
        survey = project.design.survey
        parts: list[str] = []
        parts.append("## 2.1 研究现状梳理")
        if survey.approaches:
            a1, a2 = survey.approaches[0], survey.approaches[1]
            rest = survey.approaches[2:]
            p1 = f"一类可选方案是{a1.name}，{self._clean(a1.summary)}。"
            if a1.pros:
                p1 += "它的可取之处在于" + "、".join(self._clean(x) for x in a1.pros) + "；"
            if a1.cons:
                p1 += "局限在于" + "、".join(self._clean(x) for x in a1.cons) + "。"
            parts.append(p1)
            parts.append(
                f"另一类方案是{a2.name}，{self._clean(a2.summary)}。"
                "这一方案在可解释性与实现复杂度之间做了取舍，具体取舍在下文对比中说明。"
            )
            if rest:
                parts.append("再向外延伸，" + "；".join(
                    f"{a.name}：{self._clean(a.summary)}" for a in rest
                ) + "，这些路线对依赖或算力有更高要求。")
        else:
            parts.append("现有公开资料的梳理工作尚在进行，相关条目标记为待补充（TODO-待填）。")
        parts.append(
            "从公开资料看，这类问题的研究通常沿两条主线展开：一条强调方法本身的"
            "通用性与可解释性，一条强调在特定约束下的可落地性。前者给出丰富的理论"
            "工具与对比基准，后者则更关注资源受限场景下的取舍。本课题所处的条件决定了"
            "必须同时考虑这两条线，既要有站得住的依据，也要能在有限资源上跑通。"
        )
        if project.thesis.citations:
            marks = " ".join(f"{{{{claim:{cid(c.id)}}}}}" for c in project.thesis.citations)
            parts.append(f"本章引用的文献条目见参考文献 {marks}，题录核验通过前一律标注“待核验”。")

        parts.append("## 2.2 方案对比与选型")
        if survey.gaps:
            parts.append("把各路线放回本课题的约束里看，仍有两点需要正视：" +
                         "；".join(self._clean(g) for g in survey.gaps) + "。")
        parts.append((self._clean(survey.conclusion) or "选型结论待架构阶段补齐（TODO-待填）") + "。")
        parts.append("两条入选方案都能在当前约束下跑通，实验对比可以直接复现；"
                     "未纳入实现范围的方案并不等于没有价值，只是在当前预算与硬件条件下"
                     "无法保证结果可复现，相关比较留待后续条件具备时再做。")
        parts.append(
            "选型的判断维度可以归纳为四点：实现成本、运行环境、可复现性与可解释性。"
            "实现成本决定能否在零预算下完成；运行环境决定方案能否在普通 PC 上跑通；"
            "可复现性决定实验能否被第三方重复；可解释性决定论文结论能否被清晰陈述。"
            "四个维度综合权衡后，得出上文选型结论。"
        )

        parts.append("## 2.3 需求归纳")
        parts.append("功能性需求来自题目目标，非功能性需求约束可复现、成本、运行环境与"
                     "数据标注方式。两类需求在绪论已逐条列出，这里不再重复。设计阶段的"
                     "模块与接口都回扣这些条目，非功能约束则体现在不引入额外服务、"
                     "数据显式标注等取舍上。")
        parts.append(
            "需求到设计的映射关系如下：功能性需求对应系统的核心模块与接口，"
            "非功能性需求对应技术选型与数据标注策略。每一条需求都能在设计阶段的"
            "模块、接口或实验设置中找到落点，避免出现“写了需求却不实现、实现了却不"
            "验收”的脱节。"
        )
        parts.append("本章小结：候选方案按依赖与算力条件分层比较，选型结论受预算和硬件约束；"
                     "需求条目与绪论保持一致，分析过程中没有新增题面之外的功能。未被选中的"
                     "路线在局限说明中留有交代，避免在正文里抬高任何一方的结论。")
        return self._space_cjk("\n\n".join(parts))

    def _chapter3(self, project: Project, cid) -> tuple[str, list[str]]:
        arch = project.design.architecture
        parts: list[str] = []
        ch3_claims: list[str] = []

        parts.append("## 3.1 总体架构")
        modules = arch.modules
        if modules:
            first, second = modules[0], modules[1]
            parts.append(
                f"系统按数据流向拆成若干模块。{first.name}负责{self._clean(first.responsibility)}"
                f"（{{{{claim:{cid(first.id)}}}}}）；{second.name}负责"
                f"{self._clean(second.responsibility)}（{{{{claim:{cid(second.id)}}}}}）。"
            )
            if len(modules) > 2:
                rest = modules[2:]
                parts.append("在此基础上，" + "；".join(
                    f"{m.name}负责{self._clean(m.responsibility)}"
                    f"（{{{{claim:{cid(m.id)}}}}}）" for m in rest
                ) + "。")
            parts.append("这一划分让每个模块可以单独验证，模块之间的接口边界也随之固定。")
        else:
            parts.append("模块划分待架构阶段补齐（TODO-待填）。")
        if arch.data_flow:
            parts.append("数据流转过程：" + self._clean(arch.data_flow) + "。")
        parts.append("从输入到输出的整条链路上，上游模块只把约定好的数据结构交给下游，"
                     "不共享内部状态；这样任何一个模块都可以单独替换或重跑，出问题时也能"
                     "沿接口边界定位。")

        parts.append("## 3.2 模块与接口设计")
        if project.design.interfaces:
            iface_sentences = []
            for iface in project.design.interfaces:
                iface_sentences.append(
                    f"{iface.name}由{iface.producer}交给{iface.consumer}，"
                    f"约定为{self._clean(iface.contract) or '待补充'}"
                    f"（{{{{claim:{cid(iface.id)}}}}}）"
                )
            parts.append("模块之间的交接通过明确接口完成：" + "；".join(iface_sentences) + "。")
        else:
            parts.append("接口清单待补充（TODO-待填）。")
        parts.append("接口契约先于实现确定下来，字段顺序、缺失值处理与键名在模块交接处保持"
                     "一致；后续调整实现时不改变契约，避免上下游互相牵制。")
        if arch.tech_stack:
            stack = "；".join(f"{t.layer}选用{t.choice}" for t in arch.tech_stack)
            parts.append("技术选型上，" + stack + "，不引入数据库等额外服务。")

        parts.append("## 3.3 实验设置与初步结果")
        for exp in project.design.experiments:
            parts.append(
                f"实验{exp.id}：{exp.name}。设置：{self._clean(exp.setup) or '待补充'}，"
                f"状态为{exp.status}（{{{{claim:{cid(exp.id)}}}}}）。"
            )
            if exp.conclusion:
                parts.append(f"实验结论：{self._clean(exp.conclusion)}。")
        for metric in project.design.metrics:
            if metric.value is not None:
                parts.append(
                    f"指标{metric.id} {metric.name}的实测值为{metric.value:g}"
                    f"{self._unit_text(metric.unit)}，测试方法："
                    f"{self._clean(metric.method) or '见日志'}（{{{{claim:{cid(metric.id)}}}}}）。"
                )
            else:
                ref = f"（{{{{claim:{cid(metric.id)}}}}})" if cid(metric.id) else ""
                parts.append(f"指标{metric.id} {metric.name}待实测（TODO-待填），"
                             f"目标{self._clean(metric.target) or '待补充'}，暂不给出数值{ref}。")
        for run in project.design.runs:
            parts.append(
                f"运行记录{run.id}：命令`{run.cmd}`，退出码{run.exit_code}，"
                f"耗时{run.duration_s:g}秒，日志见{run.log_path or '待补充'}"
                f"（{{{{claim:{cid(run.id)}}}}}）。"
            )
        screenshots = [a for a in project.design.artifacts if getattr(a, "kind", "") == "screenshot"]
        if screenshots:
            marks = " ".join(
                f"{{{{claim:{cid(art.id)}}}}}" for art in screenshots if cid(art.id)
            )
            parts.append(
                "运行阶段由 runner 在沙箱中真实执行并采集了系统运行截图" +
                marks +
                "，作为代码可运行、可仿真的直接证据；截图随附录图表一并给出，"
                "演示数据只说明流程是否跑通，不代表真实业务或真实硅片结果。"
            )
        parts.append("实验只在独立的测试集上评估，不拿训练样本参与指标计算；指标数值由 runner "
                     "解析运行日志回填，正文不手工誊写。演示数据为脚本生成，指标反映的是"
                     "流程是否跑通，不代表真实场景下的精度水平。")
        if not project.design.experiments and not project.design.metrics and not project.design.runs:
            parts.append("实验与运行记录尚未产出，本节数值一律待实测（TODO-待填），"
                         "待 runner 在沙箱中真实执行后回填。")
        parts.append("本章小结：模块与接口均来自设计阶段登记的条目，数值以 runner 真实执行"
                     "日志为准；缺测项只标注 TODO-待填，不凭印象补全。合成数据的局限会在"
                     "后续接入真实数据后重新检验。")

        body = self._space_cjk("\n\n".join(parts))
        ch3_claims = self._claims_for(body)
        return body, ch3_claims

    # ----------------------------------------------------------------- 摘要
    def _abstract(self, project: Project, cid) -> tuple[str, str]:
        t = project.topic
        metric_sentence_zh, metric_sentence_en = self._abstract_metrics(project, cid)
        mod_names = "、".join(m.name for m in project.design.architecture.modules) or "若干模块"
        abstract_zh = (
            self._join_sentences(self._sentence(t.background),
            "本课题要解决的问题是：" + self._clean(t.problem) + "。围绕这一问题，"
            "设计并实现了一个可在普通 PC 上运行的原型系统。"
            f"系统按{mod_names}等模块组织，模块间通过约定接口交接数据。"
            "实验环节用固定随机种子生成合成数据，先复现基线再与改进方案对照，"
            "全部运行结果由子进程真实执行后回填，并由溯源闸门逐条核对。"
            f"{metric_sentence_zh}受预算与硬件条件限制，"
            "文献检索与近年方法对比留待后续补充；演示数据为脚本生成的合成数据，"
            "非真实结果，接入真实数据后需重新评估。")
        )
        abstract_en = self._abstract_en(project, cid, metric_sentence_en)
        return abstract_zh, abstract_en

    def _abstract_en(self, project: Project, cid, metric_sentence_en: str) -> str:
        t = project.topic
        domain = (t.domain or "").strip() or "demo"
        mods = ", ".join(m.name for m in project.design.architecture.modules[:4]) or "several modules"
        tail = (
            "Experiments run with a fixed random seed on synthetic data: the baseline is "
            "reproduced first, then compared with the improved variant, and every reported "
            "number is back-filled from the real sub-process execution log instead of being "
            "written by hand. A traceability gate checks each claim against the recorded "
            "metrics, experiments and run logs, so numbers without evidence are rejected "
            "before export. The work is further constrained by budget and hardware, the "
            "literature survey and the comparison with recent methods are left as follow-up, "
            "and all demo data must be re-evaluated once real data is connected. "
            "Code, figures and execution logs are kept inside the run directory so that a "
            "reviewer can replay the whole process. "
        )
        if domain == "web":
            return (
                f"This project designs and implements a web application titled \"{t.title}\". "
                f"The system is organized into modules including {mods}, connected by fixed "
                "interfaces. The application is launched locally and its core pages are verified "
                f"through HTTP requests. {metric_sentence_en}{tail}"
                "The demo uses placeholder data and must not be read as real business records."
            )
        if domain == "ic":
            return (
                f"This project designs and implements a digital integrated circuit titled \"{t.title}\". "
                f"The design is organized into stages including {mods}, connected by fixed "
                "interfaces. The RTL is compiled and simulated with iverilog, producing a waveform "
                f"dump as evidence. {metric_sentence_en}{tail}"
                "The demo is a teaching-grade RTL, not a complete commercial implementation."
            )
        return (
            f"This project designs and implements a prototype titled \"{t.title}\". "
            f"The system is organized into modules including {mods}, connected by fixed interfaces. "
            f"{metric_sentence_en}{tail}"
            "The demo data is synthetic and must not be read as real records."
        )

    def _abstract_metrics(self, project: Project, cid) -> tuple[str, str]:
        zh_parts, en_parts = [], []
        for m in project.design.metrics:
            if m.value is not None and cid(m.id):
                zh_parts.append(f"{m.name}为{m.value:g}（{{{{claim:{cid(m.id)}}}}}）")
                en_parts.append(f"{m.name} = {m.value:g} ({{{{claim:{cid(m.id)}}}}})")
        if zh_parts:
            return "在合成演示数据上，原型的" + "，".join(zh_parts) + "。", \
                   "On the synthetic demo data, the prototype reaches " + \
                   ", ".join(en_parts) + ". "
        return "各项指标目前待实测（TODO-待填），暂不报告数值。", \
               "The metrics are pending real runs and are not reported yet. "

    # ----------------------------------------------------------------- 辅助
    @staticmethod
    def _clean(text: str) -> str:
        """压平内部换行与多余空白；中文标点两侧不留半角空格；去掉末尾标点供拼接。"""
        flat = re.sub(r"\s+", " ", (text or "").strip())
        flat = re.sub(r"\s+([，。；：、！？])", r"\1", flat)
        flat = re.sub(r"([，。；：、！？])\s+", r"\1", flat)
        flat = re.sub(r"(?<=[一-鿿])\s+(?=[一-鿿])", "", flat)
        return flat.rstrip("。！！？?!.；;，, ")

    @classmethod
    def _sentence(cls, text: str) -> str:
        """整理为完整一句：去尾标点重复，缺终止符补句号。"""
        t = cls._clean(text)
        if t and t[-1] not in "。！？!?":
            t += "。"
        return t

    @classmethod
    def _join_sentences(cls, *parts: str) -> str:
        """多句拼接：去尾部空白，缺终止标点补句号；再统一中文与英文/数字间空格。"""
        buf = ""
        for p in parts:
            t = cls._clean(p).strip()
            if not t:
                continue
            if buf and buf[-1] not in "。！？!?；;：:，、" and t[0] not in "，。；：、！？":
                buf += "。"
            buf += t
        if buf and buf[-1] not in "。！？!?":
            buf += "。"
        return cls._space_cjk(buf)

    @staticmethod
    def _space_cjk(text: str) -> str:
        """中文与英文/编号/数字之间补半角空格（编号夹在中文之间时两侧都补）。"""
        text = re.sub(r"([一-鿿])\s*([A-Za-z0-9][A-Za-z0-9._:/-]*)", r"\1 \2", text)
        text = re.sub(r"([A-Za-z0-9][A-Za-z0-9._:/-]*)\s*([一-鿿])", r"\1 \2", text)
        text = text.replace("TODO- 待填", "TODO-待填")
        return text

    @staticmethod
    def _unit_text(unit: str) -> str:
        if not unit or len(unit) > 12 or "取值" in unit or "待" in unit:
            return ""
        return f" {unit}"

    @staticmethod
    def _claims_for(body: str) -> list[str]:
        return re.findall(r"\{\{claim:(C\d+)\}\}", body)

    def _outline(self, project: Project) -> list[_Outline]:
        d = project.design
        return [
            _Outline(no="1", title="绪论", sections=[
                _Section(no="1.1", title="研究背景与问题",
                         points=[project.topic.background.strip(), project.topic.problem.strip()]),
                _Section(no="1.2", title="研究目标与需求", points=list(project.topic.objectives)),
                _Section(no="1.3", title="论文组织结构", points=["说明各章安排"]),
            ]),
            _Outline(no="2", title="相关技术与需求分析", sections=[
                _Section(no="2.1", title="研究现状梳理",
                         points=[a.name for a in d.survey.approaches]),
                _Section(no="2.2", title="方案对比与选型", points=d.survey.gaps),
                _Section(no="2.3", title="需求归纳", points=[r.text for r in project.requirements]),
            ]),
            _Outline(no="3", title="系统设计与实现", sections=[
                _Section(no="3.1", title="总体架构", points=[m.name for m in d.architecture.modules]),
                _Section(no="3.2", title="模块与接口设计", points=[i.name for i in d.interfaces]),
                _Section(no="3.3", title="实验设置与初步结果", points=[e.name for e in d.experiments]),
            ]),
        ]

    def _citations(self, project: Project) -> list[_Citation]:
        from urllib.parse import urlparse
        existing = [_Citation(**c.model_dump()) for c in project.thesis.citations]
        for cite in existing:
            # 站点根 URL 不是具体条目：结构性归一为待核，不保留"已证实/已证伪"结论
            path = urlparse(cite.url).path.strip() if cite.url else ""
            if path in ("", "/"):
                cite.exists = None
                cite.verified_by = "none"
        if len(existing) >= 3:
            return existing
        for i in range(len(existing) + 1, 4):
            existing.append(_Citation(
                id=f"CT{i}", raw="", title="", authors=[], venue="", year=None,
                doi="", url="", exists=None, verified_by="none", checked_at=None,
            ))
        return existing

    @staticmethod
    def _write_chapter_files(ctx: Context, project: Project, chapters: list[_Chapter]) -> list[dict]:
        arts: list[dict] = []
        thesis_dir = ctx.run_dir / "thesis"
        thesis_dir.mkdir(parents=True, exist_ok=True)
        for ch in chapters:
            # 人读副本：标记已替换成脚标；带标记源文在 project.json 的 body 中
            cleaned = replace_markers(ch.body, project)
            f = ctx.run_dir / ch.file
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(cleaned, encoding="utf-8")
            rel = ctx.store.relpath(f) if hasattr(ctx.store, "relpath") else f.relative_to(ctx.run_dir).as_posix()
            arts.append({
                "id": f"ART-W{ch.no}",
                "kind": "doc",
                "path": rel,
                "produced_by": "writer",
                "sha256": "",
                "bytes": f.stat().st_size,
            })
        return arts
