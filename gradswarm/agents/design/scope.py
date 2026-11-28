"""Scope agent (design track, stage ``scope``).

Turns the topic configuration into a bounded project scope: derived
requirements, in/out of scope, deliverables and risks. Writes only
``requirements`` and ``design.scope``. Everything is derived from the topic
config — no domain wording is hard-coded in this module.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, field_validator

from ...core.schema import Requirement, Risk
from ..base import BaseAgent, Context


class _ScopePatch(BaseModel):
    requirements: list[Requirement]
    design: dict

    @field_validator("requirements", mode="before")
    @classmethod
    def _coerce_requirements(cls, value):
        """容忍模型把需求写成 {functional: [...], nonfunctional: [...]} 的形式。

        部分端点不按“数组”返回，而是按分类分组；这里统一拍平成 Requirement
        列表，并补上缺失的 id，避免整条链路因为格式差异被闸门卡死。
        """
        if isinstance(value, dict):
            flat: list[dict] = []
            for key, items in value.items():
                key_text = str(key).lower()
                kind = "nonfunctional" if ("nonfunc" in key_text or "非功能" in key_text or "约束" in key_text) else "functional"
                if not isinstance(items, list):
                    items = [items]
                for item in items:
                    if isinstance(item, str):
                        flat.append({"text": item, "type": kind})
                    elif isinstance(item, dict):
                        data = dict(item)
                        data.setdefault("type", kind)
                        flat.append(data)
            value = flat
        if isinstance(value, list):
            fixed: list[dict] = []
            for idx, item in enumerate(value, start=1):
                if isinstance(item, str):
                    item = {"text": item}
                elif not isinstance(item, dict):
                    continue
                data = dict(item)
                data.setdefault("id", f"R{idx}")
                data.setdefault("text", str(data.get("desc") or data.get("description") or ""))
                # 模型可能用中文枚举，统一映射回 schema 的英文取值。
                type_text = str(data.get("type", "functional")).lower()
                data["type"] = "nonfunctional" if ("非功能" in type_text or "nonfunc" in type_text or "约束" in type_text) else "functional"
                prio_text = str(data.get("priority", "must")).lower()
                if prio_text in ("must", "should", "nice"):
                    data["priority"] = prio_text
                elif any(word in prio_text for word in ("高", "必须", "必")):
                    data["priority"] = "must"
                elif any(word in prio_text for word in ("中", "应", "重要")):
                    data["priority"] = "should"
                else:
                    data["priority"] = "nice"
                status_text = str(data.get("status", "confirmed"))
                data["status"] = "confirmed" if ("确认" in status_text or status_text == "confirmed") else "assumed"
                fixed.append(data)
            return fixed
        return value


class ScopeAgent(BaseAgent):
    name = "scope"
    stage = "scope"
    # 需求、范围、风险全部可由题录（objectives / constraints）确定性派生，
    # 模型输出坏掉时退回模板比整条流水线 abort 更合理。
    allow_template_fallback = True

    def prompt(self, ctx: Context) -> tuple[str, list[dict]]:
        topic = ctx.project.topic
        system = "你是毕业设计需求分析 agent，只输出 JSON。"
        messages = [
            {"role": "user", "content": f"题目：{topic.title}\n背景：{topic.background}\n"
                                          f"问题：{topic.problem}\n目标：{topic.objectives}"}
        ]
        return system, messages

    def output_model(self) -> Optional[type[BaseModel]]:
        return _ScopePatch

    def mock_output(self, ctx: Context) -> dict:
        topic = ctx.project.topic

        requirements: list[Requirement] = []
        # 功能需求：逐条由 topic.objectives 派生。
        for idx, obj in enumerate(topic.objectives, start=1):
            requirements.append(
                Requirement(
                    id=f"R{idx}",
                    text=obj,
                    type="functional",
                    priority="must",
                    source="user",
                    status="confirmed",
                )
            )
        # 非功能需求：来自约束与可复现性要求。
        n = len(requirements)
        nonfunctional = [
            ("可复现性：固定随机种子，提供一键复现脚本，结果可重复", "must"),
            ("低成本：零采购费用，不依赖商业数据接口或付费模型额度", "should"),
            ("环境受限：普通 PC、无独立显卡即可运行", "must"),
            ("数据如实标注：演示用合成数据须在代码与文档中显式标注", "must"),
        ]
        for j, (text, priority) in enumerate(nonfunctional, start=1):
            requirements.append(
                Requirement(
                    id=f"R{n + j}",
                    text=text,
                    type="nonfunctional",
                    priority=priority,  # type: ignore[arg-type]
                    source="assumption",
                    status="assumed",
                )
            )

        in_scope = list(topic.objectives) + [
            "可运行的原型工程与一键复现脚本",
            "实验指标计算、记录与产物归档",
            "基于真实实验产物撰写论文初稿",
        ]
        out_of_scope = [
            "真实外部数据接入（本期以合成演示数据为主，真实数据待后续接入）",
            "多用户生产环境部署与并发支撑",
            "移动端应用",
            "依赖 GPU 或重型第三方框架的深度学习模型训练",
        ]
        deliverables = [
            "纯标准库、可直接运行的原型工程",
            "实验日志、指标记录与产物清单",
            "论文初稿及配套图表",
        ]
        risks = [
            Risk(
                id="RSK1",
                desc="合成演示数据与真实场景分布可能存在偏差，结论不能直接外推到真实监测场景。",
                mitigation="代码与论文显式标注合成数据；live 阶段接入真实数据后必须重跑实验并复核结论。",
            ),
            Risk(
                id="RSK2",
                desc="免费大模型输出的 JSON 格式可能不稳定，影响后续阶段解析。",
                mitigation="统一做 schema 校验并允许一轮 repair 重试；校验不过则由闸门阻断，不写入事实库。",
            ),
            Risk(
                id="RSK3",
                desc="运行环境受限（无 GPU、低预算），重依赖方案无法落地。",
                mitigation="选型限定纯 CPU、纯标准库的轻量方案；第三方依赖仅在 live 评估阶段按需引入。",
            ),
        ]

        return {
            "requirements": [r.model_dump(exclude_none=True) for r in requirements],
            "design": {
                "scope": {
                    "in_scope": in_scope,
                    "out_of_scope": out_of_scope,
                    "deliverables": deliverables,
                    "risks": [r.model_dump(exclude_none=True) for r in risks],
                }
            },
        }

    def extra_validate(self, patch: dict, ctx: Context) -> list[str]:
        issues: list[str] = []
        design = patch.get("design") or {}
        scope = (design.get("scope") if isinstance(design, dict) else None) or {}

        def _items(value) -> list:
            if isinstance(value, list):
                return value
            if isinstance(value, dict):
                out: list = []
                for v in value.values():
                    out.extend(v if isinstance(v, list) else [v])
                return out
            return []

        if len(_items(scope.get("in_scope"))) < 3:
            issues.append("scope.in_scope 至少 3 条")
        if len(_items(scope.get("out_of_scope"))) < 2:
            issues.append("scope.out_of_scope 至少 2 条")
        if len(_items(scope.get("deliverables"))) < 2:
            issues.append("scope.deliverables 至少 2 条")
        for risk in _items(scope.get("risks")):
            if isinstance(risk, dict) and not risk.get("mitigation"):
                issues.append(f"风险 {risk.get('id')} 缺少 mitigation")

        reqs = _items(patch.get("requirements"))
        if len(reqs) < 4:
            issues.append("requirements 至少 4 条")

        def _type_of(item) -> str:
            if not isinstance(item, dict):
                return ""
            text = str(item.get("type") or "").lower()
            return "nonfunctional" if ("非功能" in text or "nonfunc" in text) else "functional"

        if not any(_type_of(r) == "functional" for r in reqs):
            issues.append("requirements 至少 1 条 functional")
        if not any(_type_of(r) == "nonfunctional" for r in reqs):
            issues.append("requirements 至少 1 条 nonfunctional")
        return issues
