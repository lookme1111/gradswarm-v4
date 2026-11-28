"""Survey agent (design track, stage ``survey``).

Compares candidate solution approaches against the topic constraints and
records the chosen direction. Citations are copied verbatim from the local
whitelist ``gradswarm/knowledge/references.yaml`` (real standards / official
docs only); no paper, author, journal or year is invented here. Writes
``design.survey`` and ``thesis.citations``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel

from ..base import BaseAgent, Context

ROOT = Path(__file__).resolve().parents[3]
REFS_PATH = ROOT / "gradswarm" / "knowledge" / "references.yaml"


class _SurveyPatch(BaseModel):
    design: dict
    thesis: dict


def _load_whitelist() -> list[dict]:
    if not REFS_PATH.exists():
        return []
    data = yaml.safe_load(REFS_PATH.read_text(encoding="utf-8")) or {}
    return list(data.get("entries", []))


class SurveyAgent(BaseAgent):
    # 三条技术路线本来就由题录与平台能力派生，模型只负责措辞；
    # 格式化失败时退回模板，避免在 survey 就被迫停机。
    allow_template_fallback = True
    name = "survey"
    stage = "survey"

    def prompt(self, ctx: Context) -> tuple[str, list[dict]]:
        topic = ctx.project.topic
        system = "你是方案调研 agent，只输出 JSON；不得编造文献。"
        messages = [{"role": "user", "content": f"题目：{topic.title}\n关键词：{topic.keywords}"}]
        return system, messages

    def output_model(self) -> Optional[type[BaseModel]]:
        return _SurveyPatch

    def mock_output(self, ctx: Context) -> dict:
        topic = ctx.project.topic
        domain = (topic.domain or "").strip() or "demo"
        if domain == "web":
            approaches, gaps, conclusion = self._survey_web(topic)
        elif domain == "ic":
            approaches, gaps, conclusion = self._survey_ic(topic)
        else:
            approaches, gaps, conclusion = self._survey_demo(topic)

        citations: list[dict] = []
        for i, ref in enumerate(_load_whitelist(), start=1):
            year = ref.get("year")
            raw_bits = [ref.get("title", "")]
            if ref.get("venue"):
                raw_bits.append(str(ref["venue"]))
            if year is not None:
                raw_bits.append(f"({year})")
            if ref.get("url"):
                raw_bits.append(str(ref["url"]))
            citations.append(
                {
                    "id": f"CT{i}",
                    "raw": "，".join(raw_bits),
                    "title": ref.get("title", ""),
                    "authors": list(ref.get("authors", [])),
                    "venue": ref.get("venue", ""),
                    "year": year,
                    "doi": ref.get("doi", ""),
                    "url": ref.get("url", ""),
                    "exists": None,
                    "verified_by": "none",
                    "checked_at": None,
                }
            )

        return {
            "design": {
                "survey": {
                    "approaches": approaches,
                    "gaps": gaps,
                    "conclusion": conclusion,
                }
            },
            "thesis": {"citations": citations},
        }

    def _survey_demo(self, topic) -> tuple[list, list, str]:
        domain = topic.keywords[0] if topic.keywords else topic.title[:12]
        approaches = [
            {
                "id": "A1",
                "name": "统计基线（滑动平均 / 指数平滑）",
                "summary": f"面向{domain}场景的经典时序基线，用历史窗口均值作为下一时刻预测，不引入额外参数训练。",
                "pros": ["实现极简、纯标准库可完成", "结果直观、可解释性强"],
                "cons": ["难以捕捉趋势与突变", "对噪声敏感"],
                "relevance": "high",
                "citations": [],
            },
            {
                "id": "A2",
                "name": "滞后特征 + 最小二乘线性回归",
                "summary": "构造滞后项与滑动统计特征，用闭式最小二乘求解线性系数，纯 Python 实现、无需第三方数值库。",
                "pros": ["轻量、可在普通 CPU 上运行", "系数可解释，便于在论文中分析"],
                "cons": ["线性假设限制了表达能力", "对异常点较敏感"],
                "relevance": "high",
                "citations": [],
            },
            {
                "id": "A3",
                "name": "传统非线性机器学习（决策树 / 核方法）",
                "summary": "用树模型或核方法拟合非线性时序关系，通常依赖第三方数值/机器学习库。",
                "pros": ["可建模非线性关系", "成熟工具箱丰富"],
                "cons": ["引入额外第三方依赖", "调参与数据量要求更高"],
                "relevance": "mid",
                "citations": [],
            },
            {
                "id": "A4",
                "name": "深度学习时序模型（LSTM / Transformer）",
                "summary": "深度序列模型建模长程依赖，通常需要 GPU 训练与较大数据量。",
                "pros": ["长序列建模能力强", "工程范式成熟"],
                "cons": ["算力与依赖门槛高", "小样本下容易过拟合"],
                "relevance": "low",
                "citations": [],
            },
        ]
        gaps = [
            "离线 mock 模式未联网做文献检索，近年相关工作与对比实验待 live 模式补充。",
            "合成演示数据与真实场景分布的差异，需接入真实数据后复核方案结论。",
        ]
        conclusion = (
            "结合预算为零、无独立显卡的约束，原型采用 A1 作为基线、A2 作为改进方案，"
            "在留出集上对比误差指标；A3/A4 依赖额外第三方库或算力，本期不纳入实现范围。"
        )
        return approaches, gaps, conclusion

    def _survey_web(self, topic) -> tuple[list, list, str]:
        title = topic.title
        approaches = [
            {
                "id": "A1",
                "name": "原生 HTML/CSS/JS（无框架）",
                "summary": f"针对「{title}」，用原生前端 + 轻量后端实现，零构建、易部署、易复现。",
                "pros": ["零构建、开箱即用", "依赖最少，部署简单，便于论文复现"],
                "cons": ["复杂交互开发效率较低", "工程化能力弱于框架方案"],
                "relevance": "high",
                "citations": [],
            },
            {
                "id": "A2",
                "name": "前端框架 + REST 后端（React/Vue + Flask/FastAPI）",
                "summary": "组件化前端 + REST 后端分层，工程化程度高，适合功能较完整的系统。",
                "pros": ["组件化开发，交互能力强", "前后端分离，可维护性高"],
                "cons": ["引入构建与依赖", "对新手有学习成本"],
                "relevance": "high",
                "citations": [],
            },
            {
                "id": "A3",
                "name": "服务端渲染 / 全栈框架",
                "summary": "服务端渲染页面，适合内容型站点，SEO 与首屏友好。",
                "pros": ["首屏与 SEO 友好", "一套语言全栈"],
                "cons": ["交互丰富场景略笨重", "部署形态较固定"],
                "relevance": "mid",
                "citations": [],
            },
            {
                "id": "A4",
                "name": "低代码 / 无代码平台搭建",
                "summary": "用低代码平台快速搭建原型，投入小但可定制性有限。",
                "pros": ["搭建极快", "无需写大量代码"],
                "cons": ["可定制性差，难体现设计工作量", "不利于作为毕业设计的技术深度"],
                "relevance": "low",
                "citations": [],
            },
        ]
        gaps = [
            "离线 mock 模式未联网检索，同类系统的工程实践与设计模式待 live 模式补充。",
            "界面美观程度与交互细节需以实际运行截图验证，无法仅凭文字描述。",
        ]
        conclusion = (
            "结合零预算、需可复现与可截图验证的约束，原型采用 A1 或 A2（视技术栈偏好），"
            "分层实现前后端并用实际运行截图佐证；A4 技术深度不足，不纳入毕业设计实现范围。"
        )
        return approaches, gaps, conclusion

    def _survey_ic(self, topic) -> tuple[list, list, str]:
        title = topic.title
        approaches = [
            {
                "id": "A1",
                "name": "单周期实现",
                "summary": f"针对「{title}」，每条指令一个时钟周期完成，结构简单。",
                "pros": ["控制逻辑简单、易于验证", "适合教学与入门"],
                "cons": ["时钟周期受最长路径限制", "吞吐与频率难提升"],
                "relevance": "mid",
                "citations": [],
            },
            {
                "id": "A2",
                "name": "多周期实现",
                "summary": "将指令拆分为多个状态，复用数据通路资源。",
                "pros": ["资源利用率高于单周期", "周期权衡更灵活"],
                "cons": ["控制状态机复杂", "吞吐仍受限制"],
                "relevance": "mid",
                "citations": [],
            },
            {
                "id": "A3",
                "name": "流水线实现",
                "summary": "划分取指/译码/执行/访存/写回多级，重叠执行提升吞吐。",
                "pros": ["吞吐显著提升", "体现完整微架构设计能力"],
                "cons": ["需处理冒险与旁路", "设计与验证复杂度高"],
                "relevance": "high",
                "citations": [],
            },
            {
                "id": "A4",
                "name": "乱序 / 超标量实现",
                "summary": "乱序发射与多发射，追求高性能，复杂度最高。",
                "pros": ["性能上限高", "贴近现代处理器设计"],
                "cons": ["设计验证工作量巨大", "本科阶段难以完整交付"],
                "relevance": "low",
                "citations": [],
            },
        ]
        gaps = [
            "离线 mock 模式未联网检索，近年处理器微架构优化工作待 live 模式补充。",
            "综合/仿真指标需以实际波形与资源报告为准，mock 阶段仅为规划。",
        ]
        conclusion = (
            "结合本科可交付与可验证的约束，采用 A3 流水线方案（配合所选优化部件），"
            "以仿真波形与资源报告量化时延与面积；A4 复杂度超出本科范围，不纳入实现。"
        )
        return approaches, gaps, conclusion

    def extra_validate(self, patch: dict, ctx: Context) -> list[str]:
        issues: list[str] = []
        survey = patch.get("design", {}).get("survey", {})
        approaches = survey.get("approaches", [])
        if len(approaches) < 4:
            issues.append("survey.approaches 至少 4 条")
        for ap in approaches:
            if len(ap.get("pros", [])) < 2:
                issues.append(f"方案 {ap.get('id')} pros 至少 2 条")
            if len(ap.get("cons", [])) < 2:
                issues.append(f"方案 {ap.get('id')} cons 至少 2 条")
        if len(survey.get("gaps", [])) < 2:
            issues.append("survey.gaps 至少 2 条")
        for ct in patch.get("thesis", {}).get("citations", []):
            if ct.get("exists") is not None:
                issues.append(f"引用 {ct.get('id')} 未经核验不得填写 exists")
            if ct.get("verified_by") != "none":
                issues.append(f"引用 {ct.get('id')} verified_by 必须为 none")
        return issues
