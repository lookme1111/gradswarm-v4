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
from . import codegen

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
        kind = codegen.select_ic_kind(topic.title)
        if kind == "dds":
            return self._survey_dds(topic)
        if kind == "uart":
            return self._survey_uart(topic)
        return self._survey_riscv(topic)

    def _survey_dds(self, topic) -> tuple[list, list, str]:
        title = topic.title
        approaches = [
            {
                "id": "A1",
                "name": "专用 DDS 芯片（AD9833/AD9850 等）",
                "summary": f"针对「{title}」，采用集成 DDS 芯片，片内集成相位累加与波形表，外围配置即可输出。",
                "pros": ["集成度高、相位噪声与杂散指标好", "开发以寄存器配置为主，上手快"],
                "cons": ["需采购专用芯片，违背零预算约束", "功能与位宽固化、不可重构，难以体现设计深度"],
                "relevance": "mid",
                "citations": [],
            },
            {
                "id": "A2",
                "name": "模拟锁相环（PLL）频率合成",
                "summary": "以压控振荡器加锁相环实现频率合成，是经典的模拟频率合成路线。",
                "pros": ["技术成熟、相位噪声低", "输出频率范围宽"],
                "cons": ["频率切换慢、相位不连续", "模拟器件多、体积大，数字化与集成度低"],
                "relevance": "low",
                "citations": [],
            },
            {
                "id": "A3",
                "name": "基于 FPGA 的直接数字频率合成（相位累加 + 波形查找表）",
                "summary": "在 FPGA 内以相位累加器按频率控制字累加相位，再经波形映射输出三角/方波/正弦，全数字、参数化。",
                "pros": ["频率分辨率高、切换快且相位连续", "全数字可重构，开源 EDA 工具链即可仿真综合，零预算可交付"],
                "cons": ["输出受相位位宽与查找表深度影响，存在量化杂散", "需自行设计累加与波形映射并完成验证"],
                "relevance": "high",
                "citations": [],
            },
            {
                "id": "A4",
                "name": "MCU 软件 DDS（定时器 + DAC 软件生成）",
                "summary": "用单片机定时器中断软件更新相位并经 DAC 输出波形，以软件方式实现 DDS。",
                "pros": ["实现简单、修改灵活", "硬件成本低、无需可编程逻辑"],
                "cons": ["受 CPU 指令速度限制，输出频率与采样率低", "占用处理器、波形精度与实时性差"],
                "relevance": "mid",
                "citations": [],
            },
        ]
        gaps = [
            "离线 mock 模式未联网检索，近年 DDS 相位抖动与杂散抑制的改进工作待 live 模式补充。",
            "量化杂散与频率分辨率需以实际仿真波形和综合资源报告为准，mock 阶段仅为规划。",
        ]
        conclusion = (
            "结合零预算、可重构与可验证的约束，采用 A3 基于 FPGA 的直接数字频率合成方案，"
            "以参数化相位累加与波形映射实现多波形、频率可调，并以仿真波形与资源报告量化分辨率、"
            "时延与面积；A1 需采购芯片、A2 数字化程度低，均不纳入本期实现。"
        )
        return approaches, gaps, conclusion

    def _survey_uart(self, topic) -> tuple[list, list, str]:
        title = topic.title
        approaches = [
            {
                "id": "A1",
                "name": "专用 UART 芯片（8250/16550 等）",
                "summary": f"针对「{title}」，采用成熟的通用异步收发器芯片，外接即可完成串并转换。",
                "pros": ["功能成熟稳定、兼容性好", "无需自行设计收发逻辑"],
                "cons": ["需外部器件、增加板级面积与成本", "功能固化、波特率与缓冲不可按需重构"],
                "relevance": "mid",
                "citations": [],
            },
            {
                "id": "A2",
                "name": "软件模拟串口（GPIO bit-banging）",
                "summary": "用通用 GPIO 由软件按位翻转电平模拟异步时序，不依赖专用硬件控制器。",
                "pros": ["不占用硬件资源、引脚分配灵活", "实现门槛低、便于快速验证"],
                "cons": ["时序精度受中断抖动影响、易出错", "占用 CPU，波特率受限且难以稳定连续收发"],
                "relevance": "low",
                "citations": [],
            },
            {
                "id": "A3",
                "name": "基于 FPGA 的硬件 UART 控制器（波特率时钟 + 收发状态机 + 数据缓冲）",
                "summary": "在 FPGA 内以波特率时钟发生器、发送/接收有限状态机和数据缓冲构建可配置 UART，硬件并行、时序精确。",
                "pros": ["时序由硬件保证、波特率可配置", "可与其他逻辑单片集成、可重构，开源工具链即可验证"],
                "cons": ["需自行设计状态机并处理亚稳态与采样", "缓冲深度与误码校验需在验证中覆盖"],
                "relevance": "high",
                "citations": [],
            },
            {
                "id": "A4",
                "name": "高速串行总线 / 桥接方案（USB、SPI 转串口）",
                "summary": "以 USB 或 SPI 等高速总线经桥接芯片转换为异步串口，追求更高带宽与通用性。",
                "pros": ["带宽高、可扩展多路与高速通信", "生态与协议栈丰富"],
                "cons": ["协议复杂、需额外收发器或 IP 核", "对简单异步通信属过度设计，偏离题目重点"],
                "relevance": "low",
                "citations": [],
            },
        ]
        gaps = [
            "离线 mock 模式未联网检索，近年 UART 误码校验与亚稳态处理的工程实践待 live 模式补充。",
            "波特率误差与资源占用需以实际仿真和综合报告为准，mock 阶段仅为规划。",
        ]
        conclusion = (
            "结合零预算、单片集成与可验证的约束，采用 A3 基于 FPGA 的硬件 UART 控制器，"
            "以波特率时钟加收发状态机实现可配置异步通信，并以仿真波形与资源报告量化时延与面积；"
            "A1 需外部器件、A2 时序不稳、A4 过度设计，均不纳入本期实现。"
        )
        return approaches, gaps, conclusion

    def _survey_riscv(self, topic) -> tuple[list, list, str]:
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
