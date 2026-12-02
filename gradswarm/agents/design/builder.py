"""Builder agent (design track, stage ``builder``).

Generates the runnable demo engineering project: a pure-stdlib Python pipeline
plus a short README. The generated code uses only the standard library, needs
no GPU and no third-party package, and labels every data point as synthetic
demo data. Artifacts are registered through :mod:`gradswarm.exec.artifacts`
(sha256 / bytes / relative path). The builder self-checks with ``py_compile``;
a compile failure is reported as an issue instead of being hidden.

Writes ``design.artifacts`` only.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

from ...core.schema import Artifact
from ..base import AgentResult, BaseAgent, Context, parse_json_block
from ...exec import artifacts as art_lib
from .architect import _evaluation
from . import codegen

# 网页类型名映射（用于页面展示文案）
SUBTYPE_NAMES = {
    "dashboard": "数据可视化看板",
    "management": "管理系统",
    "showcase": "展示型网站",
    "ecommerce": "电商应用",
    "tool": "工具应用",
    "community": "社区平台",
}


def _wizard(topic) -> dict:
    """读取 topic 的 wizard 字段（选题向导记录），不存在则返回空 dict。"""
    extra = getattr(topic, "model_extra", None)
    if isinstance(extra, dict):
        w = extra.get("wizard")
        if isinstance(w, dict):
            return w
    return {}

PIPELINE_TEMPLATE = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
__TOPIC_TITLE__ —— 演示原型 pipeline（纯 Python 标准库，无第三方依赖，无 GPU）。

注意：本脚本生成与处理的均为【合成演示数据】，仅用于跑通工程与指标流程，
不代表任何真实监测/观测结果；接入真实数据后必须重跑全部实验。
"""
from __future__ import annotations

import csv
import json
import math
import random
from pathlib import Path

TOPIC_TITLE = "__TOPIC_TITLE__"
DOMAIN_KEYWORD = "__DOMAIN__"
METRIC_A = "__METRIC_A__"
METRIC_B = "__METRIC_B__"
UNIT = "__UNIT__"
SEED = __SEED__
N_POINTS = 240
TRAIN_RATIO = 0.8
ROLL_WINDOW = 3


def generate_series(n: int, seed: int) -> list[float]:
    """生成确定性的合成演示序列（趋势 + 周期 + 均匀噪声）。"""
    rng = random.Random(seed)
    series: list[float] = []
    for i in range(n):
        trend = 0.02 * i
        seasonal = 8.0 * math.sin(2 * math.pi * i / 24.0)
        noise = rng.uniform(-2.0, 2.0)
        series.append(round(30.0 + trend + seasonal + noise, 4))
    return series


def split_train_test(series: list[float], ratio: float) -> tuple[list[float], list[float]]:
    k = int(len(series) * ratio)
    return series[:k], series[k:]


def features_at(series: list[float], idx: int, window: int) -> list[float]:
    lag1 = series[idx - 1]
    lag2 = series[idx - 2]
    roll = sum(series[idx - window:idx]) / window
    return [1.0, lag1, lag2, roll]


def solve_least_squares(x_rows: list[list[float]], y: list[float]) -> list[float]:
    """闭式最小二乘：正规方程 X'X b = X'y，高斯消元求解（纯 Python）。"""
    p = len(x_rows[0])
    xtx = [[0.0] * p for _ in range(p)]
    xty = [0.0] * p
    for row, target in zip(x_rows, y):
        for i in range(p):
            xty[i] += row[i] * target
            for j in range(p):
                xtx[i][j] += row[i] * row[j]
    aug = [xtx[i] + [xty[i]] for i in range(p)]
    for col in range(p):
        pivot = max(range(col, p), key=lambda r: abs(aug[r][col]))
        aug[col], aug[pivot] = aug[pivot], aug[col]
        piv = aug[col][col] or 1e-12
        for j in range(col, p + 1):
            aug[col][j] /= piv
        for r in range(p):
            if r != col:
                factor = aug[r][col]
                if factor:
                    for j in range(col, p + 1):
                        aug[r][j] -= factor * aug[col][j]
    return [aug[i][p] for i in range(p)]


def mae(y_true: list[float], y_pred: list[float]) -> float:
    return sum(abs(a - b) for a, b in zip(y_true, y_pred)) / len(y_true)


def rmse(y_true: list[float], y_pred: list[float]) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(y_true, y_pred)) / len(y_true))


def main() -> None:
    print(f"[合成演示数据] 题目：{TOPIC_TITLE}；领域词：{DOMAIN_KEYWORD}；seed={SEED}")
    series = generate_series(N_POINTS, SEED)
    train, test = split_train_test(series, TRAIN_RATIO)

    # 基线：最近 ROLL_WINDOW 个真实值的滑动平均
    baseline_pred: list[float] = []
    for idx in range(len(train), len(series)):
        baseline_pred.append(sum(series[idx - ROLL_WINDOW:idx]) / ROLL_WINDOW)

    # 改进：滞后特征 + 最小二乘线性回归
    x_train, y_train = [], []
    for idx in range(ROLL_WINDOW, len(train)):
        x_train.append(features_at(series, idx, ROLL_WINDOW))
        y_train.append(series[idx])
    beta = solve_least_squares(x_train, y_train)

    x_test, y_test = [], []
    for idx in range(len(train), len(series)):
        x_test.append(features_at(series, idx, ROLL_WINDOW))
        y_test.append(series[idx])
    improved_pred = [sum(b * v for b, v in zip(beta, row)) for row in x_test]

    metrics = {
        METRIC_A: round(mae(y_test, improved_pred), 4),
        METRIC_B: round(rmse(y_test, improved_pred), 4),
    }
    baseline = {
        METRIC_A: round(mae(y_test, baseline_pred), 4),
        METRIC_B: round(rmse(y_test, baseline_pred), 4),
    }

    data_dir = Path(__file__).resolve().parent.parent.parent / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    csv_path = data_dir / "synthetic_series.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["# 合成演示数据（非真实监测结果）", TOPIC_TITLE])
        writer.writerow(["index", "value"])
        for i, v in enumerate(series):
            writer.writerow([i, v])

    print(f"[合成演示数据] 样本数={len(series)}，训练={len(train)}，留出={len(test)}")
    print(json.dumps(
        {"metrics": metrics, "baseline": baseline, "unit": UNIT,
         "data": "synthetic", "rows": len(series), "synthetic": True},
        ensure_ascii=False,
    ))


if __name__ == "__main__":
    main()
'''


class _BuilderPatch(BaseModel):
    design: dict


def _slug(topic_id: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_]+", "_", topic_id.strip().lower()).strip("_")
    return slug or "demo"


class BuilderAgent(BaseAgent):
    name = "builder"
    stage = "builder"

    def __init__(self) -> None:
        self._build_issues: list[str] = []

    def prompt(self, ctx: Context) -> tuple[str, list[dict]]:
        topic = ctx.project.topic
        system = "你是工程说明撰写者，只写 README 级别的说明文字，不写代码、不改模块与接口清单。"
        messages = [{"role": "user", "content": f"题目：{topic.title}"}]
        return system, messages

    def output_model(self) -> Optional[type[BaseModel]]:
        return _BuilderPatch

    def mock_output(self, ctx: Context) -> dict:
        return self._compose(ctx, "")

    # ---- live 模式：代码走模板，模型只补说明 --------------------------------
    def run(self, ctx: Context) -> AgentResult:
        """live 也走模板生成代码。

        v4 的结构性缺口在于：让模型自由产出 `design.artifacts` 时会连带改写
        `design.architecture.modules`，模块 id 丢失后 g3 闸门与论文溯源全部崩。
        这里把职责切开——代码与产物登记由模板负责（与 mock 完全同构），
        模型只负责写 README 里的“设计说明”，失败也不阻断流水线。
        """
        if ctx.router.is_mock:
            return super().run(ctx)

        ctx.logbook.log(self.stage, "agent_start", agent=self.name,
                        mode=ctx.router.info().get("profile", "?"))
        notes, notes_src = "", "fallback"
        try:
            notes = self._live_notes(ctx)
            notes_src = "live"
        except Exception as exc:  # noqa: BLE001 - 模型不给说明也必须能出工程
            ctx.logbook.log(self.stage, "builder_notes_fallback", error=str(exc)[:200])

        patch = self._compose(ctx, notes)
        issues = self._schema_issues(patch) + list(self.extra_validate(patch, ctx) or [])
        artifacts = patch.pop("__artifacts__", []) or []
        ctx.logbook.log(self.stage, "agent_done", agent=self.name,
                        source=f"live-template/{notes_src}",
                        keys=sorted(patch.keys()), issues=len(issues))
        return AgentResult(patch=patch, artifacts=artifacts, issues=issues,
                           source=f"live-template/{notes_src}", notes=notes)

    def _live_notes(self, ctx: Context) -> str:
        """只要一段纯文本设计说明，不要 JSON、不要代码。"""
        topic = ctx.project.topic
        mods = [m.name for m in ctx.project.design.architecture.modules][:6]
        ifaces = [i.name for i in ctx.project.design.interfaces][:6]
        system = (
            "你是毕业设计的工程说明撰写者。用中文写 8-15 行 Markdown 说明，内容包含："
            "工程结构、模块职责、接口约定、如何运行、演示数据的边界。"
            "不要输出代码块，不要输出 JSON，不要改写任何模块或接口清单，不要编造指标数值。"
        )
        messages = [{
            "role": "user",
            "content": (
                f"题目：{topic.title}\n专业方向：{topic.domain or 'demo'}\n"
                f"模块：{', '.join(mods) or '（未登记）'}\n"
                f"接口：{', '.join(ifaces) or '（未登记）'}\n"
                "请输出说明正文，直接给 Markdown 段落，不要加标题层级为一级标题（用 ## 起）。"
            ),
        }]
        raw = ctx.router.complete(agent=self.name, system=system, messages=messages, temperature=0.3)
        text = (raw or "").strip()
        if not text:
            raise RuntimeError("模型返回空说明")
        return text[:4000]

    def _compose(self, ctx: Context, notes: str) -> dict:
        topic = ctx.project.topic
        domain = (topic.domain or "").strip() or "demo"
        if domain == "web":
            return self._build_web(ctx, notes)
        if domain == "ic":
            return self._build_ic(ctx, notes)
        return self._build_demo(ctx, notes)

    def _register(self, ctx: Context, files: list[tuple[str, str, str]]) -> dict:
        """登记多个文件为 artifact 并返回 patch。files: [(kind, rel_path, content)]"""
        existing = list(ctx.project.design.artifacts)
        next_id = art_lib.next_artifact_id(existing)
        arts: list[Artifact] = []
        for kind, rel, content in files:
            art = art_lib.register_text(next_id, kind, rel, content, self.name, ctx.run_dir)
            arts.append(art)
            next_id = f"ART{int(art.id[3:]) + 1}"
        checked = art_lib.validate_code_artifacts(arts, ctx.run_dir)
        self._build_issues = [i["message"] for i in checked]
        for issue in checked:
            ctx.logbook.log(self.stage, "builder_issue", **issue)
        all_arts = existing + arts
        return {
            "design": {
                "artifacts": [a.model_dump(exclude_none=True) for a in all_arts]
            },
            "__artifacts__": [a.model_dump(exclude_none=True) for a in arts],
        }

    # ---- web：业务规格（模型只写这张小表，HTML 由模板拼装） -----------------
    _SPEC_SYSTEM = (
        "你是前端信息架构师。请把课题拆成一张后台界面的业务信息结构，只输出一个 JSON 对象，不要解释。\n"
        "字段要求：\n"
        "- app_name：≤16 个汉字的应用名，去掉“给/做/一个”这类口语前缀，不带标点；\n"
        "- subtitle：一行副标题（说明用途与演示数据边界）；\n"
        "- nav：3 个导航项，第一个固定为“总览”；\n"
        "- columns：3-5 个表格列，key 用英文小写下划线，label 用中文业务字段（必须来自题目本身，不许写“名称/数值”）；\n"
        "- form_fields：2-4 个录入字段，key 取 columns 里已有的 key，label 同列名；\n"
        "- form_title：录入卡片的标题（如“借用登记”）；\n"
        "- stats：4 张统计卡的 label / value / unit，value 给合理演示数字；\n"
        "- chart_title：趋势卡标题；chart_labels：8 个周标签；chart_values：8 个数字；\n"
        "- rows：3 条示例记录，键与 columns 的 key 完全一致。\n"
        "所有内容必须贴着题目业务，不要输出通用 CRUD 模板话术。"
    )

    def _web_spec(self, ctx: Context) -> dict:
        """live 由模型产出规格，mock 或模型失败时用题录派生规格，两条路同构。"""
        if not ctx.router.is_mock:
            try:
                topic = ctx.project.topic
                wiz = _wizard(topic)
                mods = [(m.name, (m.responsibility or "")[:80])
                        for m in ctx.project.design.architecture.modules][:5]
                raw = ctx.router.complete(
                    agent=self.name,
                    system=self._SPEC_SYSTEM,
                    messages=[{
                        "role": "user",
                        "content": (
                            f"题目：{topic.title}\n用途：{wiz.get('purpose') or topic.problem}\n"
                            f"目标：{topic.objectives}\n模块职责：{mods}"
                        ),
                    }],
                    temperature=0.2,
                )
                spec = self._clean_spec(parse_json_block(raw), ctx)
                ctx.logbook.log(self.stage, "web_spec", source="live",
                                columns=[c["label"] for c in spec["columns"]])
                return spec
            except Exception as exc:  # noqa: BLE001 - 规格只是外壳，坏就退回派生
                ctx.logbook.log(self.stage, "web_spec_fallback", error=str(exc)[:200])
        return self._clean_spec({}, ctx)

    @staticmethod
    def _spec_title(title: str, purpose: str = "") -> str:
        text = (purpose or title or "网页应用").strip()
        text = re.split(r"[，,。；;]", text)[0]
        text = re.sub(r"^(给|为|帮|替|我想做|我要做|做一个|做|开发|实现)", "", text).strip()
        text = re.sub(r"(做|一个|一套)", "", text)
        text = text.strip(" ：:、")
        return (text or "网页应用")[:18]

    def _clean_spec(self, raw: dict, ctx: Context) -> dict:
        """规格归一 + 缺项回填，保证模板拿到的一定是可渲染的结构。"""
        topic = ctx.project.topic
        wiz = _wizard(topic)
        raw = raw if isinstance(raw, dict) else {}
        app_name = str(raw.get("app_name") or "").strip()
        if not app_name or len(app_name) > 20:
            app_name = self._spec_title(topic.title, wiz.get("purpose", ""))

        def slug(value, idx):
            key = re.sub(r"[^a-z0-9_]", "", str(value or "").lower())
            return key or f"f{idx}"

        columns: list[dict] = []
        for i, col in enumerate(raw.get("columns") or [], start=1):
            if isinstance(col, str):
                col = {"label": col}
            if not isinstance(col, dict):
                continue
            label = str(col.get("label") or col.get("name") or "").strip()
            if not label:
                continue
            columns.append({"key": slug(col.get("key"), i), "label": label})
        if not columns:
            phrases = [p.strip() for p in re.split(r"[、，,；;]|和|与|及|含", (wiz.get("purpose") or "") + "，" + topic.title) if p.strip()]
            labels = [p[:8] for p in phrases[:3]] or ["记录"]
            columns = [{"key": f"c{i}", "label": lb} for i, lb in enumerate(labels, start=1)]
            columns.append({"key": "status", "label": "状态"})

        keys = [c["key"] for c in columns]
        fields: list[dict] = []
        for i, f in enumerate(raw.get("form_fields") or [], start=1):
            if isinstance(f, str):
                f = {"label": f}
            if not isinstance(f, dict):
                continue
            label = str(f.get("label") or "").strip()
            key = slug(f.get("key"), i)
            if key not in keys:
                key = keys[min(i - 1, len(keys) - 1)]
                label = label or next(c["label"] for c in columns if c["key"] == key)
            if not label:
                continue
            fields.append({"key": key, "label": label,
                           "placeholder": str(f.get("placeholder") or "")[:20],
                           "required": bool(f.get("required", True))})
        if not fields:
            fields = [{"key": c["key"], "label": c["label"], "placeholder": "", "required": True}
                      for c in columns[:2]]

        stats: list[dict] = []
        for s in raw.get("stats") or []:
            if not isinstance(s, dict) or not s.get("label"):
                continue
            try:
                value = int(float(s.get("value", 0)))
            except Exception:  # noqa: BLE001
                value = 0
            stats.append({"label": str(s["label"])[:12], "value": value, "unit": str(s.get("unit") or "")[:4]})
        if not stats:
            stats = [{"label": f"{app_name}记录", "value": 12, "unit": "条"},
                     {"label": "本月新增", "value": 5, "unit": "条"},
                     {"label": "待处理", "value": 3, "unit": "条"},
                     {"label": "已完成", "value": 9, "unit": "条"}]

        labels = [str(x)[:6] for x in (raw.get("chart_labels") or [])][:8] or [f"W{i}" for i in range(1, 9)]
        values: list[int] = []
        for v in (raw.get("chart_values") or [])[:8]:
            try:
                values.append(int(float(v)))
            except Exception:  # noqa: BLE001
                values.append(0)

        rows: list[dict] = []
        for r in (raw.get("rows") or [])[:5]:
            if isinstance(r, dict):
                rows.append({c["key"]: str(r.get(c["key"], ""))[:20] for c in columns})
        if not rows:
            rows = [{c["key"]: (("正常" if c["key"] == "status" else f"{c['label']}{i}"))
                     for c in columns} for i in range(1, 4)]

        nav = [str(x)[:8] for x in (raw.get("nav") or [])][:4] or ["总览", columns[0]["label"], "关于"]
        return {
            "app_name": app_name,
            "subtitle": str(raw.get("subtitle") or f"{SUBTYPE_NAMES.get(wiz.get('subtype', ''), '网页应用')} · 演示数据（非真实业务数据）")[:80],
            "nav": nav,
            "columns": columns,
            "form_fields": fields,
            "form_title": str(raw.get("form_title") or f"新增{columns[0]['label']}")[:16],
            "stats": stats,
            "chart_title": str(raw.get("chart_title") or "近 8 周数量分布")[:20],
            "chart_labels": labels,
            "chart_values": values,
            "rows": rows,
        }

    def _build_web(self, ctx: Context, notes: str = "") -> dict:
        topic = ctx.project.topic
        seed = int(ctx.project.run.seed)
        wiz = _wizard(topic)
        subtype = SUBTYPE_NAMES.get(wiz.get("subtype", ""), "网页应用")
        beauty = wiz.get("beauty", "modern")

        spec = self._web_spec(ctx)
        index_html = codegen.render_web_app(spec, beauty, seed)
        server_py = codegen.render_web_server(topic.title)
        readme = (
            f"# {topic.title} —— Web 应用\n\n"
            "> 本应用使用**演示数据**，仅用于跑通流程与采集截图，不代表真实业务数据。\n\n"
            "## 运行\n\n```bash\n"
            "python3 artifacts/web/server.py\n# 浏览器打开 http://127.0.0.1:8766\n```\n\n"
            "## 说明\n\n- 前端为单文件 `index.html`（内嵌 CSS/JS，无 CDN 依赖）；\n"
            "- `server.py` 提供零依赖静态服务；\n"
            "- 关键页面截图由 runner 阶段采集，作为论文依据。\n"
            + self._notes_block(notes)
        )
        return self._register(ctx, [
            ("code", "artifacts/web/index.html", index_html),
            ("code", "artifacts/web/server.py", server_py),
            ("doc", "artifacts/web/README.md", readme),
        ])

    def _build_ic(self, ctx: Context, notes: str = "") -> dict:
        topic = ctx.project.topic
        kind = codegen.select_ic_kind(topic.title)
        core_v = codegen.render_ic_core_by_kind(kind, topic.title)
        tb_v = codegen.render_ic_tb_by_kind(kind, topic.title)
        kind_desc = {
            "dds": "参数化 DDS 直接数字频率合成器（相位累加器 + 多波形输出）",
            "uart": "参数化 UART 并转串发送器（状态机实现）",
            "riscv": "简化三级流水 RISC-V 核（取指/译码/执行）",
        }.get(kind, "数字逻辑核")
        readme = (
            f"# {topic.title} —— RTL 工程\n\n"
            "> 教学演示级 RTL，用于跑通流程与仿真验证，非完整商用实现。\n\n"
            "## 仿真（需 iverilog）\n\n```bash\n"
            "iverilog -o sim artifacts/rtl/tb.v artifacts/rtl/core.v\n"
            "vvp sim\n```\n\n"
            f"## 说明\n\n- `core.v`：{kind_desc}；\n"
            "- `tb.v`：testbench，导出 `wave.vcd`；\n"
            "- 波形与资源报告由 runner 阶段采集，作为论文依据。\n"
            + self._notes_block(notes)
        )
        return self._register(ctx, [
            ("code", "artifacts/rtl/core.v", core_v),
            ("code", "artifacts/rtl/tb.v", tb_v),
            ("doc", "artifacts/rtl/README.md", readme),
        ])

    def _build_demo(self, ctx: Context, notes: str = "") -> dict:
        topic = ctx.project.topic
        seed = int(ctx.project.run.seed)
        domain = topic.keywords[0] if topic.keywords else topic.title[:12]
        ev = _evaluation(topic)

        # 指标名/单位优先取 architect 已写入 project.design.metrics 的登记值，
        # 缺省时回退到 topic.evaluation 配置；脚本 JSON 键严格使用这些名字。
        registered = list(ctx.project.design.metrics)
        name_a = registered[0].name if len(registered) > 0 else str(ev.get("primary_metric") or "MAE")
        name_b = registered[1].name if len(registered) > 1 else str(ev.get("secondary_metric") or "RMSE")
        unit = (registered[0].unit if registered and registered[0].unit else None) or str(ev.get("unit") or "指标值")
        slug = _slug(topic.id)

        pipeline_src = (
            PIPELINE_TEMPLATE.replace("__TOPIC_TITLE__", topic.title)
            .replace("__DOMAIN__", domain)
            .replace('"__METRIC_A__"', json.dumps(name_a, ensure_ascii=False))
            .replace('"__METRIC_B__"', json.dumps(name_b, ensure_ascii=False))
            .replace('"__UNIT__"', json.dumps(unit, ensure_ascii=False))
            .replace("__SEED__", str(seed))
        )
        rel_pipeline = f"artifacts/code/{slug}_pipeline.py"
        readme_text = (
            f"# {topic.title} —— 演示原型\n\n"
            "> 本工程使用**合成演示数据**，仅用于跑通流程，不代表真实监测结果。\n\n"
            "## 运行环境\n\n- Python 3.10+，仅标准库，无需安装第三方包，无需 GPU。\n\n"
            "## 一条命令运行\n\n```bash\n"
            f"python3 {rel_pipeline}\n```\n\n"
            "运行后：\n\n- 在 `data/synthetic_series.csv` 写入合成演示序列；\n"
            "- 标准输出最后一行为 JSON，`metrics`/`baseline` 的键名与 project.json 登记的指标名一致。\n"
            + self._notes_block(notes)
        )
        return self._register(ctx, [
            ("code", rel_pipeline, pipeline_src),
            ("doc", "artifacts/code/README.md", readme_text),
        ])

    @staticmethod
    def _notes_block(notes: str) -> str:
        """模型写的设计说明，拼到 README 末尾；空则整块不出现。"""
        text = (notes or "").strip()
        if not text:
            return ""
        return f"\n## 设计说明（由模型补充，非模板）\n\n{text}\n"

    def extra_validate(self, patch: dict, ctx: Context) -> list[str]:
        issues: list[str] = list(self._build_issues)
        arts = patch.get("design", {}).get("artifacts", [])
        code_arts = [a for a in arts if a.get("kind") == "code"]
        if not code_arts:
            issues.append("builder 至少产出 1 个 code 产物")
        for art in code_arts:
            if not art.get("sha256") or art.get("bytes", 0) == 0:
                issues.append(f"代码产物 {art.get('id')} 缺少 sha256/bytes")
        return issues
