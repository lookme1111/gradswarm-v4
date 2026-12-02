"""Architect agent (design track, stage ``architect``).

Defines modules, interfaces, tech stack, milestones, measurable metrics and
the first experiment plan. Metric definitions are derived from the topic and
the chosen approaches; domain wording comes from the topic config, not from a
hard-coded subject. Writes ``design.architecture``, ``design.interfaces``,
``design.metrics`` and ``design.experiments``.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel

from ..base import BaseAgent, Context


class _ArchitectPatch(BaseModel):
    design: dict


def _evaluation(topic) -> dict:
    """Read the optional ``evaluation`` block from the topic config.

    The frozen ``TopicCfg`` model allows extra fields; they may surface in
    ``model_extra`` or in the dumped dict depending on pydantic internals, so
    both are checked. Returns an empty dict otherwise.
    """
    dumped = topic.model_dump()
    value = dumped.get("evaluation")
    if isinstance(value, dict):
        return value
    extra = getattr(topic, "model_extra", None)
    if isinstance(extra, dict):
        value = extra.get("evaluation")
        if isinstance(value, dict):
            return value
    return {}


class ArchitectAgent(BaseAgent):
    name = "architect"
    stage = "architect"

    def prompt(self, ctx: Context) -> tuple[str, list[dict]]:
        topic = ctx.project.topic
        system = "你是系统架构 agent，只输出 JSON；指标必须可被脚本真实计算。"
        messages = [{"role": "user", "content": f"题目：{topic.title}\n约束：{topic.constraints.model_dump()}"}]
        return system, messages

    def output_model(self) -> Optional[type[BaseModel]]:
        return _ArchitectPatch

    def mock_output(self, ctx: Context) -> dict:
        topic = ctx.project.topic
        domain = (topic.domain or "").strip() or "demo"
        if domain == "web":
            return self._arch_web(topic)
        if domain == "ic":
            return self._arch_ic(topic)
        return self._arch_demo(topic)

    def _arch_demo(self, topic) -> dict:
        weeks = int(topic.constraints.weeks)
        ev = _evaluation(topic)
        unit = str(ev.get("unit") or "指标值")
        primary = str(ev.get("primary_metric") or "MAE")
        secondary = str(ev.get("secondary_metric") or "RMSE")

        modules = [
            {
                "id": "M1",
                "name": "数据准备",
                "responsibility": "生成或读取原始序列，清洗对齐后切成训练集与留出集。",
                "depends_on": [],
                "interfaces": [
                    {"id": "IF1-IN", "name": "原始时序输入", "kind": "input", "contract": "两列以上：序号/时间戳与目标取值；允许缺失行并在清洗阶段剔除。"},
                    {"id": "IF1-OUT", "name": "清洗后序列", "kind": "output", "contract": "按时间排序、无缺失取值的数值序列。"},
                ],
            },
            {
                "id": "M2",
                "name": "特征工程",
                "responsibility": "从历史序列构造滞后项与滑动均值特征，输出特征向量。",
                "depends_on": ["M1"],
                "interfaces": [
                    {"id": "IF2-OUT", "name": "特征向量", "kind": "output", "contract": "每条样本含滞后 1 阶、滞后 2 阶与滑动均值特征。"},
                ],
            },
            {
                "id": "M3",
                "name": "预测建模",
                "responsibility": "实现滑动平均基线与最小二乘回归预测器，输出逐点预测值。",
                "depends_on": ["M2"],
                "interfaces": [
                    {"id": "IF3-OUT", "name": "预测值序列", "kind": "output", "contract": "与留出集样本一一对应的预测取值。"},
                ],
            },
            {
                "id": "M4",
                "name": "评估与输出",
                "responsibility": "计算误差指标，归档产物，并以末行 JSON 输出结果。",
                "depends_on": ["M3"],
                "interfaces": [
                    {"id": "IF4-OUT", "name": "指标结果 JSON", "kind": "api", "contract": "stdout 最后一行：{\"metrics\": {\"MAE\": 数值, \"RMSE\": 数值}}。"},
                ],
            },
        ]

        interfaces = [
            {"id": "IF1", "name": "清洗后时序序列", "producer": "M1", "consumer": "M2",
             "contract": "排序后无缺失的数值序列，含时间戳与目标取值。"},
            {"id": "IF2", "name": "特征矩阵", "producer": "M2", "consumer": "M3",
             "contract": "每行 = [滞后1, 滞后2, 滑动均值]，与标签逐行对齐。"},
            {"id": "IF3", "name": "预测值序列", "producer": "M3", "consumer": "M4",
             "contract": "留出集上的逐点预测值，顺序与测试样本一致。"},
            {"id": "IF4", "name": "指标结果 JSON", "producer": "M4", "consumer": "外部实验记录",
             "contract": "stdout 末行 JSON，键为指标名，值为数值；由 runner 解析回填。"},
        ]

        tech_stack = [
            {"layer": "语言/运行时", "choice": "Python 3 标准库",
             "reason": "零第三方依赖，普通 PC 直接运行，契合无 GPU、零预算约束。", "cost_cny": 0},
            {"layer": "数据存储", "choice": "CSV 文件（标准库 csv 模块）",
             "reason": "无需数据库，便于复现与归档。", "cost_cny": 0},
            {"layer": "运行环境", "choice": "纯 CPU 本地进程",
             "reason": "符合 constraints.hardware 描述的受限环境。", "cost_cny": 0},
        ]

        w1 = max(1, weeks // 4)
        w2 = max(w1 + 1, weeks // 2)
        milestones = [
            {"id": "MS1", "week": w1, "goal": "需求确认与数据流水线打通",
             "acceptance": "可生成/读取数据并完成切分，产物落盘。"},
            {"id": "MS2", "week": w2, "goal": "两类预测器实现并在留出集对比",
             "acceptance": "基线与改进预测器均可输出预测值，指标可计算。"},
            {"id": "MS3", "week": weeks, "goal": "评估复核、论文初稿与答辩材料",
             "acceptance": "指标可溯源到运行日志，论文 claim 均可指回产物。"},
        ]

        metrics = [
            {
                "id": "MET1",
                "name": primary,
                "target": "改进预测器不高于基线滑动平均",
                "unit": unit,
                "method": f"在留出集上对改进预测器逐点计算{primary}；数据为脚本生成的合成演示数据，接入真实数据后须重跑。",
                "value": None,
                "measured_at": None,
                "evidence": None,
            },
            {
                "id": "MET2",
                "name": secondary,
                "target": "改进预测器不高于基线滑动平均",
                "unit": unit,
                "method": f"在留出集上对改进预测器逐点计算{secondary}；数据为脚本生成的合成演示数据，接入真实数据后须重跑。",
                "value": None,
                "measured_at": None,
                "evidence": None,
            },
        ]

        experiments = [
            {
                "id": "EXP1",
                "name": "留出集预测误差对比",
                "setup": "按 80% 训练 / 20% 留出切分；使用合成演示数据；对比滑动平均基线与最小二乘回归改进预测器。",
                "metrics": ["MET1", "MET2"],
                "run_ids": [],
                "status": "planned",
                "conclusion": None,
            }
        ]

        return {
            "design": {
                "architecture": {
                    "modules": modules,
                    "tech_stack": tech_stack,
                    "milestones": milestones,
                    "data_flow": "数据准备 → 特征工程 → 预测建模 → 评估输出；指标经 stdout JSON 回流到 project.json。",
                },
                "interfaces": interfaces,
                "metrics": metrics,
                "experiments": experiments,
            }
        }

    def _arch_web(self, topic) -> dict:
        weeks = int(topic.constraints.weeks)
        ev = _evaluation(topic)
        primary = str(ev.get("primary_metric") or "功能完整度")
        secondary = str(ev.get("secondary_metric") or "体验")
        unit = str(ev.get("unit") or "项")

        modules = [
            {"id": "M1", "name": "前端界面层", "responsibility": "实现页面布局、交互与数据呈现，达到题目要求的视觉与交互水准。",
             "depends_on": [], "interfaces": [
                 {"id": "IF1-OUT", "name": "用户交互与展示", "kind": "output", "contract": "可交互页面，含导航、表单/图表等核心界面。"}]},
            {"id": "M2", "name": "后端 API 层", "responsibility": "提供数据读写与业务逻辑接口，处理前端请求。",
             "depends_on": ["M1"], "interfaces": [
                 {"id": "IF2-OUT", "name": "REST 接口", "kind": "api", "contract": "HTTP 接口，返回 JSON 数据，供前端调用。"}]},
            {"id": "M3", "name": "数据持久层", "responsibility": "实现数据的存储与读取，保证数据可复现。",
             "depends_on": ["M2"], "interfaces": [
                 {"id": "IF3-OUT", "name": "数据读写", "kind": "api", "contract": "提供增删改查能力，数据落盘可复现。"}]},
            {"id": "M4", "name": "部署与预览", "responsibility": "本地起服务、导出可访问入口，采集真实运行截图作为论文依据。",
             "depends_on": ["M3"], "interfaces": [
                 {"id": "IF4-OUT", "name": "运行截图", "kind": "output", "contract": "采集关键页面截图，登记为 artifact 供论文引用。"}]},
        ]

        interfaces = [
            {"id": "IF1", "name": "页面到 API 的请求", "producer": "M1", "consumer": "M2", "contract": "前端通过 HTTP 请求获取 JSON 数据。"},
            {"id": "IF2", "name": "API 到存储的读写", "producer": "M2", "consumer": "M3", "contract": "后端调用持久层完成数据增删改查。"},
            {"id": "IF3", "name": "存储到 API 的响应", "producer": "M3", "consumer": "M2", "contract": "持久层返回数据，由 API 层封装为 JSON 响应。"},
        ]

        tech_stack = [
            {"layer": "前端", "choice": "HTML/CSS/JS（原生或轻量框架）", "reason": "零构建、易部署，契合零预算约束。", "cost_cny": 0},
            {"layer": "后端", "choice": "Python 标准库 http.server 或 Flask", "reason": "轻量、易复现。", "cost_cny": 0},
            {"layer": "存储", "choice": "JSON/CSV 文件", "reason": "无需数据库，便于归档复现。", "cost_cny": 0},
        ]

        w1 = max(1, weeks // 4)
        w2 = max(w1 + 1, weeks // 2)
        milestones = [
            {"id": "MS1", "week": w1, "goal": "界面原型与页面结构搭建", "acceptance": "核心页面可打开、可交互。"},
            {"id": "MS2", "week": w2, "goal": "后端接口与数据打通", "acceptance": "前端能通过接口读写数据。"},
            {"id": "MS3", "week": weeks, "goal": "联调、截图采集与论文材料", "acceptance": "采集真实运行截图，功能测试通过。"},
        ]

        metrics = [
            {"id": "MET1", "name": primary, "target": "核心功能全部可用", "unit": unit,
             "method": f"逐项核对题目目标中的功能点，记录已实现/未实现；以实际运行截图佐证。",
             "value": None, "measured_at": None, "evidence": None},
            {"id": "MET2", "name": secondary, "target": "界面与交互符合预期", "unit": unit,
             "method": "从页面可访问性、交互流畅度、视觉完成度三个方面给出评估；以截图佐证。",
             "value": None, "measured_at": None, "evidence": None},
        ]

        experiments = [
            {"id": "EXP1", "name": "功能测试与运行截图", "setup": "启动应用，逐项执行核心功能，采集关键页面截图。",
             "metrics": ["MET1", "MET2"], "run_ids": [], "status": "planned", "conclusion": None},
        ]

        return {
            "design": {
                "architecture": {
                    "modules": modules,
                    "tech_stack": tech_stack,
                    "milestones": milestones,
                    "data_flow": "前端界面 → 后端 API → 数据持久 → 部署预览；截图回流作为论文依据。",
                },
                "interfaces": interfaces,
                "metrics": metrics,
                "experiments": experiments,
            }
        }

    def _arch_ic(self, topic) -> dict:
        from . import codegen

        weeks = int(topic.constraints.weeks)
        ev = _evaluation(topic)
        primary = str(ev.get("primary_metric") or "latency")
        secondary = str(ev.get("secondary_metric") or "area_lut")
        unit = str(ev.get("unit") or "周期")
        kind = codegen.select_ic_kind(topic.title)

        tech_stack = [
            {"layer": "硬件描述", "choice": "Verilog HDL", "reason": "可综合的数字 IC 设计标准语言。", "cost_cny": 0},
            {"layer": "仿真", "choice": "iverilog / vvp（开源）", "reason": "零成本离线仿真与波形导出。", "cost_cny": 0},
            {"layer": "综合", "choice": "yosys（开源）", "reason": "可复现的逻辑综合与资源统计。", "cost_cny": 0},
        ]

        w1 = max(1, weeks // 4)
        w2 = max(w1 + 1, weeks // 2)
        milestones = [
            {"id": "MS1", "week": w1, "goal": "模块划分与 RTL 设计", "acceptance": "核心模块 RTL 完成，可编译。"},
            {"id": "MS2", "week": w2, "goal": "模块集成与功能仿真", "acceptance": "testbench 仿真通过，波形正确。"},
            {"id": "MS3", "week": weeks, "goal": "指标量化与论文材料", "acceptance": "波形与资源报告齐备，指标可溯源。"},
        ]

        if kind == "dds":
            modules = [
                {"id": "M1", "name": "相位累加器", "responsibility": "每个时钟沿按频率控制字 ftw 累加相位。", "depends_on": [],
                 "interfaces": [{"id": "IF1-OUT", "name": "相位地址", "kind": "output", "contract": "输出相位高 ADDR_W 位到波形映射模块。"}]},
                {"id": "M2", "name": "波形映射模块", "responsibility": "把相位地址映射为三角/方波/正弦幅度。", "depends_on": ["M1"],
                 "interfaces": [{"id": "IF2-OUT", "name": "波形幅度", "kind": "output", "contract": "输出 DATA_W 位原始幅度。"}]},
                {"id": "M3", "name": "波形选择与输出寄存器", "responsibility": "按 wave_sel 选择波形并打拍输出。", "depends_on": ["M2"],
                 "interfaces": [{"id": "IF3-OUT", "name": "输出波形", "kind": "output", "contract": "输出稳定 wave_out 到 DAC 接口。"}]},
                {"id": "M4", "name": "控制接口模块", "responsibility": "锁存 ftw 与 wave_sel 等配置参数。", "depends_on": [],
                 "interfaces": [{"id": "IF4-OUT", "name": "配置总线", "kind": "api", "contract": "并行配置 ftw/wave_sel，复位时给默认值。"}]},
            ]
            interfaces = [
                {"id": "IF1", "name": "相位到映射", "producer": "M1", "consumer": "M2", "contract": "相位地址 ADDR_W 位。"},
                {"id": "IF2", "name": "映射到选择", "producer": "M2", "consumer": "M3", "contract": "波形幅度 DATA_W 位。"},
                {"id": "IF3", "name": "配置到累加", "producer": "M4", "consumer": "M1", "contract": "频率控制字 ftw。"},
            ]
            data_flow = "控制接口配置 ftw/波形 → 相位累加 → 波形映射 → 波形选择打拍 → 输出。"
        elif kind == "uart":
            modules = [
                {"id": "M1", "name": "波特率时钟发生器", "responsibility": "按 CLKS_PER_BIT 产生位采样节拍。", "depends_on": [],
                 "interfaces": [{"id": "IF1-OUT", "name": "位时钟", "kind": "output", "contract": "每 CLKS_PER_BIT 个系统周期一个节拍。"}]},
                {"id": "M2", "name": "发送状态机", "responsibility": "IDLE/START/DATA/STOP 状态并转串输出。", "depends_on": ["M1"],
                 "interfaces": [{"id": "IF2-OUT", "name": "串行 tx", "kind": "output", "contract": "按位输出起始位、数据位、停止位。"}]},
                {"id": "M3", "name": "发送数据缓冲", "responsibility": "锁存待发送字节并逐位提供。", "depends_on": [],
                 "interfaces": [{"id": "IF3-OUT", "name": "数据字节", "kind": "api", "contract": "tx_start 时锁存 tx_byte。"}]},
                {"id": "M4", "name": "控制与状态寄存器", "responsibility": "管理 tx_busy 与启动握手。", "depends_on": ["M2"],
                 "interfaces": [{"id": "IF4-OUT", "name": "状态信号", "kind": "api", "contract": "发送期间 tx_busy=1。"}]},
            ]
            interfaces = [
                {"id": "IF1", "name": "时钟到状态机", "producer": "M1", "consumer": "M2", "contract": "位采样节拍。"},
                {"id": "IF2", "name": "缓冲到状态机", "producer": "M3", "consumer": "M2", "contract": "待发送 8 位数据。"},
                {"id": "IF3", "name": "状态机到控制", "producer": "M2", "consumer": "M4", "contract": "忙/完成状态。"},
            ]
            data_flow = "锁存 tx_byte → 波特率节拍 → 状态机逐位输出 tx → 停止位 → 释放 busy。"
        else:
            modules = [
                {"id": "M1", "name": "取指级", "responsibility": "根据 PC 取指，处理取指与分支跳转。", "depends_on": [],
                 "interfaces": [{"id": "IF1-OUT", "name": "指令流", "kind": "output", "contract": "输出当前指令与 PC 到译码级。"}]},
                {"id": "M2", "name": "译码级", "responsibility": "译码并生成控制信号、读取寄存器。", "depends_on": ["M1"],
                 "interfaces": [{"id": "IF2-OUT", "name": "译码信号", "kind": "output", "contract": "输出控制信号与操作数到执行级。"}]},
                {"id": "M3", "name": "执行级", "responsibility": "ALU 运算与分支/跳转判定。", "depends_on": ["M2"],
                 "interfaces": [{"id": "IF3-OUT", "name": "运算结果", "kind": "output", "contract": "输出运算结果与访存地址。"}]},
                {"id": "M4", "name": "访存级", "responsibility": "读写数据存储器。", "depends_on": ["M3"],
                 "interfaces": [{"id": "IF4-OUT", "name": "访存结果", "kind": "output", "contract": "输出访存数据到写回级。"}]},
            ]
            interfaces = [
                {"id": "IF1", "name": "取指到译码", "producer": "M1", "consumer": "M2", "contract": "指令 + PC。"},
                {"id": "IF2", "name": "译码到执行", "producer": "M2", "consumer": "M3", "contract": "控制信号 + 操作数。"},
                {"id": "IF3", "name": "执行到访存", "producer": "M3", "consumer": "M4", "contract": "运算结果 + 访存地址。"},
            ]
            data_flow = "取指 → 译码 → 执行 → 访存；模块间通过寄存器接口传递。"

        metrics = [
            {"id": "MET1", "name": primary, "target": "满足设计约束", "unit": unit,
             "method": f"由仿真/参数量化{primary}；以波形或报告截图佐证。",
             "value": None, "measured_at": None, "evidence": None},
            {"id": "MET2", "name": secondary, "target": "面积/资源占用可控", "unit": unit,
             "method": f"由 yosys 综合报告统计{secondary}；以资源报告佐证。",
             "value": None, "measured_at": None, "evidence": None},
        ]
        # 保证有一个 runner 能直接实测的 latency 指标，避免题目特有指标无法回填导致图表缺失
        existing_names = {str(m["name"]).strip().lower() for m in metrics}
        if not any(n in ("latency", "周期", "时延") for n in existing_names):
            metrics.append({
                "id": f"MET{len(metrics)+1}", "name": "latency", "target": "仿真周期数",
                "unit": "周期", "method": "testbench 仿真从 $finish 时间换算实际周期数。",
                "value": None, "measured_at": None, "evidence": None,
            })

        experiments = [
            {"id": "EXP1", "name": "功能仿真与资源评估", "setup": "testbench 跑功能仿真导出波形；yosys 综合统计资源。",
             "metrics": [m["id"] for m in metrics], "run_ids": [], "status": "planned", "conclusion": None},
        ]

        return {
            "design": {
                "architecture": {
                    "modules": modules,
                    "tech_stack": tech_stack,
                    "milestones": milestones,
                    "data_flow": data_flow,
                },
                "interfaces": interfaces,
                "metrics": metrics,
                "experiments": experiments,
            }
        }

    @staticmethod
    def _normalize_interfaces(arch: dict, design: dict) -> None:
        """把模型自造的接口 kind（http/rest/数据库/页面…）压回 input/output/api。

        schema 里 kind 只认这三个值，模型爱写 "rest"/"db"/"ui"，合并补丁直接报错，
        整条流水线就此中断——归一比让模型重试更可靠。
        """
        def coerce(raw) -> str:
            kind = str(raw or "").strip().lower()
            if kind in ("input", "output", "api"):
                return kind
            if any(k in kind for k in ("in", "读入", "输入", "请求", "request", "query")):
                return "input"
            if any(k in kind for k in ("out", "输出", "响应", "response", "页面", "ui", "view", "展示")):
                return "output"
            return "api"

        def fix_list(items) -> None:
            if not isinstance(items, list):
                return
            for item in items:
                if isinstance(item, dict):
                    item["kind"] = coerce(item.get("kind"))

        for mod in arch.get("modules", []) or []:
            if isinstance(mod, dict):
                fix_list(mod.get("interfaces"))
        fix_list(design.get("interfaces"))

    def extra_validate(self, patch: dict, ctx: Context) -> list[str]:
        issues: list[str] = []
        design = patch.get("design", {})
        arch = design.get("architecture", {})
        self._normalize_interfaces(arch, design)
        if len(arch.get("modules", [])) < 4:
            issues.append("architecture.modules 至少 4 个")
        for mod in arch.get("modules", []):
            if not mod.get("interfaces"):
                issues.append(f"模块 {mod.get('id')} 至少 1 个 interface")
            if str(mod.get("name", "")).endswith("模块"):
                issues.append(f"模块 {mod.get('id')} 名称不得自带“模块”二字")
            resp = str(mod.get("responsibility", ""))
            if resp.startswith("负责") or "围绕" in resp:
                issues.append(f"模块 {mod.get('id')} 职责须为动词开头的一句人话")
        if len(design.get("interfaces", [])) < 3:
            issues.append("design.interfaces 至少 3 条")
        for stack in arch.get("tech_stack", []):
            if not stack.get("reason"):
                issues.append(f"技术栈 {stack.get('layer')} 缺少 reason")
            if float(stack.get("cost_cny", 0)) != 0:
                issues.append("演示原型技术栈成本必须为 0（零成本起步）")
        if len(arch.get("milestones", [])) < 3:
            issues.append("milestones 至少 3 个")
        metrics = design.get("metrics", [])
        if len(metrics) < 2:
            issues.append("metrics 至少 2 个")
        for m in metrics:
            if not m.get("method") or not m.get("unit"):
                issues.append(f"指标 {m.get('id')} 缺少 method/unit")
            if m.get("unit") == "与目标取值同量纲":
                issues.append(f"指标 {m.get('id')} unit 仍是占位文本")
        exp = design.get("experiments", [])
        if not exp:
            issues.append("experiments 至少 1 条")
        return issues
