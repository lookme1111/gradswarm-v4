"""reviewer（stage=reviewer）：规则审稿，不依赖模型也能跑 mock。

检查项：
- 三章齐全，每章 claims >= 2，标记可解析；
- 正文阿拉伯数字能在 project 数值集合中对上（对不上 = major，疑似编造）；
- 引用被写成“已证实”却没有核验记录 = blocker；
- 审稿结果写入 ``thesis.review``；无阻塞问题的章节置 ``reviewed``，阻塞项留 open 供回退 writer。
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from gradswarm.agents.base import AgentResult, BaseAgent, Context
from gradswarm.agents.thesis.writer import BANNED_WORDS
from gradswarm.verify.traceability import check_traceability, chapter_body, CLAIM_RE


class _Issue(BaseModel):
    id: str
    severity: str = "minor"
    where: str = ""
    desc: str
    status: str = "open"


class _ChapterStatus(BaseModel):
    no: str
    title: str
    status: str = "draft"
    file: str = ""
    words: int = 0
    claims: list[str] = Field(default_factory=list)
    body: str = ""


class _ReviewBody(BaseModel):
    review: dict
    chapters: list[_ChapterStatus]


class ReviewPatch(BaseModel):
    thesis: _ReviewBody


class ReviewerAgent(BaseAgent):
    name = "reviewer"
    stage = "reviewer"

    def prompt(self, ctx: Context) -> tuple[str, list[dict]]:
        system = "你是论文审稿人。只依据 project.json 核查正文证据链与写作规范，不替作者补写结论。"
        messages = [{"role": "user", "content": "请对当前 thesis 草稿给出审稿意见。"}]
        return system, messages

    def output_model(self) -> type[BaseModel] | None:
        return ReviewPatch

    # ------------------------------------------------------------ live 走规则
    def run(self, ctx: Context) -> AgentResult:
        """审稿在 live 也走规则核查，不让模型口述“有没有问题”。

        审稿的价值是可复核：每条意见都对应 project.json 里的具体字段或磁盘文件。
        模型自由产出的意见缺 id/desc、层级乱定，还会把 blocker 随口判出来，
        闸门因此反复卡死；这里保持规则路径，模型不参与判定。
        """
        if ctx.router.is_mock:
            return super().run(ctx)

        ctx.logbook.log(self.stage, "agent_start", agent=self.name,
                        mode=ctx.router.info().get("profile", "?"))
        patch = self.mock_output(ctx)
        issues = self._schema_issues(patch) + list(self.extra_validate(patch, ctx) or [])
        artifacts = patch.pop("__artifacts__", []) or []
        ctx.logbook.log(self.stage, "agent_done", agent=self.name, source="live-rule",
                        keys=sorted(patch.keys()), issues=len(issues))
        return AgentResult(patch=patch, artifacts=artifacts, issues=issues, source="live-rule",
                           notes=str(patch.get("__notes__", "")))

    def mock_output(self, ctx: Context) -> dict:
        project = ctx.project
        issues: list[_Issue] = []
        seq = {"n": 0}

        def add(severity: str, where: str, desc: str) -> None:
            seq["n"] += 1
            issues.append(_Issue(id=f"I{seq['n']}", severity=severity, where=where, desc=desc))

        # 溯源闸门结果转成审稿意见
        for gi in check_traceability(project, ctx.run_dir):
            sev = gi.severity if gi.severity in ("blocker", "major", "minor") else "major"
            add(sev, gi.code, gi.message)

        claims = {c.id for c in project.thesis.claims}

        # 章节齐全度 + 每章 claims >= 2
        chapters = list(project.thesis.chapters)
        if len(chapters) < 3:
            add("major", "outline", f"仅 {len(chapters)} 章，验收要求前三章齐全")

        blocked_chapters: set[str] = set()
        for ch in chapters:
            where = f"chapter {ch.no}"
            body = chapter_body(ch, ctx.run_dir)
            if not body:
                add("blocker", where, "正文为空")
                blocked_chapters.add(ch.no)
                continue
            if len(ch.claims) < 2:
                add("major", where, f"本章证据 claim 仅 {len(ch.claims)} 条，要求 >= 2")
                blocked_chapters.add(ch.no)
            for marker in CLAIM_RE.findall(body):
                if marker not in claims:
                    add("blocker", where, f"标记 {{{{claim:{marker}}}}} 无法解析")
                    blocked_chapters.add(ch.no)
            # 模板腔/宣传词提示
            for word in BANNED_WORDS:
                if word in ("首先", "其次", "最后"):
                    if body.count(word) >= 2:
                        add("minor", where, f"出现多处“{word}”，建议改为自然过渡")
                elif word in body:
                    add("minor", where, f"出现模板腔/宣传词“{word}”，建议改写")
            # 落盘的人读副本不得残留裸标记
            if ch.file and ctx.run_dir is not None:
                disk = ctx.run_dir / ch.file
                if disk.exists() and CLAIM_RE.search(disk.read_text(encoding="utf-8")):
                    add("major", where, f"{ch.file} 残留裸 {{{{claim:...}}}} 标记")

        # 引用诚信：标了 exists=True 却没有核验来源
        for cite in project.thesis.citations:
            if cite.exists is True and cite.verified_by == "none":
                add("blocker", cite.id, "引用被标记为已证实，但 verified_by 仍为 none")

        chapter_status: list[_ChapterStatus] = []
        for ch in chapters:
            has_blocker = any(i.where.startswith(f"chapter {ch.no}") and i.severity == "blocker"
                              for i in issues)
            chapter_status.append(_ChapterStatus(
                no=ch.no, title=ch.title,
                status="draft" if has_blocker or ch.no in blocked_chapters else "reviewed",
                file=ch.file, words=ch.words, claims=list(ch.claims),
                body=getattr(ch, "body", "") or "",
            ))

        return {
            "thesis": {
                "review": {"issues": [i.model_dump() for i in issues], "rounds": 1},
                "chapters": [c.model_dump() for c in chapter_status],
            },
            "__notes__": f"审稿完成：{len(issues)} 条意见（blocker "
                         f"{sum(i.severity == 'blocker' for i in issues)}）。",
        }
