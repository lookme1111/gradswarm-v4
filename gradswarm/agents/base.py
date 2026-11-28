"""Base agent contract (FROZEN by P0).

An agent is a pure function: (project.json + config) -> patch dict + artifacts.
It never edits files of other agents and never writes `meta` (orchestrator owns it).
`run()` here is the single execution path for both mock and live mode, so the
nine agents behave identically no matter which provider is behind them.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)

#: 允许把 mock 输出当作“结构示例”塞进提示词的阶段（纯计算、不落盘）。
_EXAMPLE_STAGES = {"scope", "survey", "architect"}


@dataclass
class Context:
    """Everything an agent may touch. Built by the orchestrator."""

    store: Any
    router: Any
    profile: dict
    run_dir: Path
    logbook: Any
    sandbox: Any = None

    @property
    def project(self):
        return self.store.project


@dataclass
class AgentResult:
    patch: dict = field(default_factory=dict)
    artifacts: list = field(default_factory=list)
    notes: str = ""
    issues: list = field(default_factory=list)
    source: str = "mock"


def _balance_json(frag: str) -> str:
    """把被截断的 JSON 片段补成可解析的形状：补引号、丢尾逗号、补括号。"""
    stack: list[str] = []
    in_str = False
    esc = False
    for ch in frag:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            stack.append("}")
        elif ch == "[":
            stack.append("]")
        elif ch in "}]" and stack:
            stack.pop()
    out = frag + ('"' if in_str else "")
    out = out.rstrip().rstrip(",")
    return out + "".join(reversed(stack))


def _salvage_json(raw: str) -> Optional[dict]:
    """模型把 JSON 写到一半就被截断（免费端点常见）时，尽量救出前缀对象。

    从尾部往回找逗号/右括号边界，逐次闭合再试解析；救不出来返回 None，
    由上层按“校验失败”处理或退回模板，绝不拿半截数据当真。
    """
    start = raw.find("{")
    if start < 0:
        return None
    body = raw[start:]
    cut = len(body)
    for _ in range(80):
        cut = max(body.rfind(",", 0, cut), body.rfind("}", 0, cut), body.rfind("]", 0, cut))
        if cut <= 1:
            return None
        try:
            obj = json.loads(_balance_json(body[:cut]))
        except Exception:  # noqa: BLE001 - 每个候选边界都可能失败，继续往前退
            continue
        if isinstance(obj, dict):
            return obj
    return None


def parse_json_block(raw: str) -> dict:
    """Parse the first JSON object out of a model reply (tolerates code fences).

    免费/第三方端点经常在 JSON 后面再补一句“以上为结果”之类的话，
    json.loads 会直接报 Extra data；这里用 raw_decode 只吃到第一个完整对象为止。
    若对象本身被截断（Expecting ',' delimiter 之类），再走一次闭合补救。
    """
    raw = _FENCE.sub("", (raw or "").strip())
    if not raw:
        raise ValueError("模型返回空内容")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    dec = json.JSONDecoder()
    start = raw.find("{")
    if start < 0:
        raise ValueError("模型输出里没有 JSON 对象")
    try:
        obj, _end = dec.raw_decode(raw[start:])
    except json.JSONDecodeError:
        obj = _salvage_json(raw)
        if obj is None:
            raise
    if not isinstance(obj, dict):
        raise ValueError("模型输出的 JSON 不是对象")
    return obj


def brief(project, *, max_runs: int = 5, max_chars: int = 6000) -> dict:
    """Compact, prompt-friendly digest of the single source of truth."""
    d = {
        "topic": project.topic.model_dump(exclude_none=True),
        "requirements": [r.model_dump(exclude_none=True) for r in project.requirements],
        "scope": project.design.scope.model_dump(exclude_none=True),
        "survey": {
            "approaches": [a.model_dump(exclude_none=True) for a in project.design.survey.approaches],
            "gaps": project.design.survey.gaps,
            "conclusion": project.design.survey.conclusion,
        },
        "architecture": project.design.architecture.model_dump(exclude_none=True),
        "interfaces": [i.model_dump(exclude_none=True) for i in project.design.interfaces],
        "metrics": [m.model_dump(exclude_none=True) for m in project.design.metrics],
        "experiments": [e.model_dump(exclude_none=True) for e in project.design.experiments],
        "runs": [r.model_dump(exclude_none=True) for r in project.design.runs[-max_runs:]],
        "artifacts": [a.model_dump(exclude_none=True) for a in project.design.artifacts],
        "outline": [o.model_dump(exclude_none=True) for o in project.thesis.outline],
        "citations": [c.model_dump(exclude_none=True) for c in project.thesis.citations],
    }
    blob = json.dumps(d, ensure_ascii=False)
    if len(blob) > max_chars:  # keep prompts cheap on free tiers
        d["artifacts"] = d["artifacts"][-3:]
        d["runs"] = d["runs"][-2:]
    return d


class BaseAgent:
    name: str = "agent"
    stage: str = ""
    #: live 端点连续两次输出不合规时，是否允许退回模板。
    #: 只对“可由题录确定性派生、不编造外部数据”的阶段开启（scope / survey）。
    allow_template_fallback: bool = False

    # ---- to be implemented by subclasses -----------------------------------
    def prompt(self, ctx: Context) -> tuple[str, list[dict]]:
        raise NotImplementedError

    def output_model(self) -> Optional[type[BaseModel]]:
        return None

    def mock_output(self, ctx: Context) -> dict:
        raise NotImplementedError(
            f"{self.name}: mock_output() is mandatory — the platform must run without any API key"
        )

    def extra_validate(self, patch: dict, ctx: Context) -> list[str]:
        return []

    # ---- shared execution path --------------------------------------------
    def run(self, ctx: Context) -> AgentResult:
        ctx.logbook.log(self.stage, "agent_start", agent=self.name, mode=ctx.router.info().get("profile", "?"))
        if ctx.router.is_mock:
            patch, source = self.mock_output(ctx), "mock"
        else:
            try:
                patch, source = self._live_output(ctx), "live"
            except Exception as exc:  # noqa: BLE001 - 端点不稳定不能拖垮整条流水线
                if not self.allow_template_fallback:
                    raise
                ctx.logbook.log(self.stage, "agent_fallback", agent=self.name, error=str(exc)[:300])
                patch, source = self.mock_output(ctx), "live-template"
                patch["__notes__"] = (
                    f"{patch.get('__notes__', '')}模型连续两次输出不合规（{str(exc)[:120]}），"
                    "本阶段已按题录确定性模板生成，未编造外部数据。"
                )

        issues = self._schema_issues(patch) + list(self.extra_validate(patch, ctx) or [])
        artifacts = patch.pop("__artifacts__", []) or []
        ctx.logbook.log(self.stage, "agent_done", agent=self.name, source=source,
                        keys=sorted(patch.keys()), issues=len(issues))
        return AgentResult(patch=patch, artifacts=artifacts, issues=issues, source=source,
                           notes=str(patch.get("__notes__", "")))

    def _live_output(self, ctx: Context) -> dict:
        system, messages = self.prompt(ctx)
        model = self.output_model()
        schema = model.model_json_schema() if model else None
        if schema is not None:
            # 免费/第三方端点普遍不按 response_format 的 schema 约束，必须把 schema
            # 明写进提示词，否则模型会自创字段与类型，整条链路在合并补丁时才炸。
            system = (
                f"{system}\n\n"
                "输出要求：只输出一个 JSON 对象，不要 Markdown 代码块、不要解释文字。\n"
                "必须严格遵循下面的 JSON Schema，字段名与类型不可更改；"
                "schema 里是 array 就必须输出数组（哪怕只有一个元素），是 string 就必须输出字符串。\n"
                f"{json.dumps(schema, ensure_ascii=False)}"
            )
            # _ScopePatch 这类模型的 design 字段是裸 dict，schema 给不出内部结构；
            # 用 mock_output 的同构样例补足“字段长什么样”，避免模型自由发挥。
            if self.stage in _EXAMPLE_STAGES:
                try:
                    example = self.mock_output(ctx)
                    system += (
                        "\n\n下面是同构示例，只用来示意字段名与嵌套形状；"
                        "内容必须依据本题重新生成，不得照抄示例里的标题、数据和产物路径：\n"
                        + json.dumps(example, ensure_ascii=False)[:3000]
                    )
                except Exception:  # noqa: BLE001 - 样例缺失不影响主流程
                    pass
        # 界面里启用的技能/智能体约束真正注入提示词（此前只有字段、从未接线）
        try:
            from gradswarm.core import registry
            extra = registry.enabled_prompt(
                getattr(getattr(ctx.project, "topic", None), "domain", "") or "",
                self.stage,
            )
            if extra:
                system = f"{system}\n\n{extra}"
                ctx.logbook.log(self.stage, "skill_prompt", agent=self.name,
                                chars=len(extra))
        except Exception:  # noqa: BLE001 - 注册表异常不应阻断主流程
            pass

        last_error = ""
        for attempt in range(2):  # one silent repair round
            raw = ctx.router.complete(
                agent=self.name,
                system=system,
                messages=messages + ([{"role": "user", "content": f"上一次输出不合规：{last_error}。只输出合法 JSON。"}] if last_error else []),
                schema=schema,
                temperature=0.2,
            )
            try:
                patch = parse_json_block(raw)
                if model:
                    validated = model.model_validate(patch)
                    # 用校验后的规范化结果覆盖原始字段：各 agent 的 field_validator
                    # 会把模型的松散格式（如把需求写成 {functional: [...]}）拍平，
                    # 若只 validate 不回填，合并补丁时仍会撞 schema。
                    patch.update(validated.model_dump(exclude_none=True))
                return patch
            except Exception as exc:  # noqa: BLE001 - repair loop is intentional
                last_error = str(exc)[:400]
                ctx.logbook.log(self.stage, "agent_repair", agent=self.name, error=last_error)
        raise RuntimeError(f"{self.name}: model output failed validation twice: {last_error}")

    def _schema_issues(self, patch: dict) -> list[str]:
        model = self.output_model()
        if model is None or not isinstance(patch, dict):
            return []
        try:
            model.model_validate({k: v for k, v in patch.items() if not k.startswith("__")})
            return []
        except Exception as exc:  # noqa: BLE001
            return [f"schema: {str(exc)[:300]}"]
