"""选题向导：把向导答案转成 topic 配置（驱动 init 生成 project.json）。

纯函数：``build_topic(domain_id, answers) -> dict``，返回可被
``TopicCfg.model_validate`` 的题目配置。不写文件、不碰网络，便于测试。

向导答案会被原样记录到 topic 的 ``wizard`` 字段（extra 允许），供后续
agent 追溯"这个题目是怎么被确认出来的"。
"""
from __future__ import annotations

from typing import Any

from gradswarm.core import domains
from gradswarm.core.errors import ConfigError


def _find_option(domain: dict, step_id: str, option_id: str) -> dict | None:
    for step in domain.get("wizard", {}).get("steps", []):
        if step.get("id") != step_id:
            continue
        for opt in step.get("options", []):
            if opt.get("id") == option_id:
                return opt
    return None


def _opt_name(domain: dict, step_id: str, option_id: str) -> str:
    opt = _find_option(domain, step_id, option_id)
    return opt.get("name", option_id) if opt else option_id


def _base_name(name: str) -> str:
    """去掉 'xxx / yyy' 里的斜杠别名，取更通用的主体名。"""
    return name.split(" / ")[0].strip()


def _clean_title(text: str) -> str:
    """把用户的一句“用途描述”收成能当论文题目的短句。

    用户常写「给实验室做设备借用与归还的后台管理系统，含借用人登记、超期提醒」，
    整句直接当题目会又长又口语；这里只保留主句并剥掉口语前缀。
    """
    import re
    text = re.split(r"[，,。；;]", (text or "").strip())[0]
    text = re.sub(r"^(那么|我想|我要|要|给|为|帮|替|做一个|做|开发|实现)", "", text).strip()
    text = re.sub(r"(做一个|做|一个|一套)", "", text)
    text = text.strip(" ：:、")
    return text[:22]


def _purpose_terms(text: str) -> list[str]:
    """从用途句里抽出业务词，供关键词与表头使用（不引入“精美/现代”这类审美词）。

    只看逗号后的补充分句：主句本身是题目，拆出来的碎片不能当关键词。
    """
    import re
    clauses = re.split(r"[，,。；;]", text or "")
    tail = "，".join(clauses[1:]) if len(clauses) > 1 else (text or "")
    parts = [p.strip() for p in re.split(r"[、，,；;]|和|与|及|含", tail) if p.strip()]
    out: list[str] = []
    for p in parts:
        p = re.sub(r"^(含|包括|支持|实现|完成|具有|以及)", "", p).strip()
        p = re.sub(r"^(给|为|帮|做)", "", p).strip()
        if 2 <= len(p) <= 12 and p not in out:
            out.append(p)
    return out[:4]


def _topic_id(domain_id: str, title: str) -> str:
    """生成 ASCII 安全且稳定的 topic id：domain 前缀 + 标题 md5 前 8 位。

    中文标题无法直接作目录名，故用哈希；同标题同 id，稳定可追溯。
    """
    import hashlib
    h = hashlib.md5((title or "").encode("utf-8")).hexdigest()[:8]
    return f"{domain_id}_{h}"


# --------------------------------------------------------------------------- #
# web
# --------------------------------------------------------------------------- #
def _build_web(domain: dict, answers: dict) -> dict:
    subtype = answers.get("subtype", "")
    beauty = answers.get("beauty_level", "")
    purpose = (answers.get("purpose") or "").strip()
    stack = answers.get("stack") or []
    custom_title = (answers.get("title") or "").strip()

    subtype_name = _opt_name(domain, "subtype", subtype)
    beauty_name = _opt_name(domain, "beauty", beauty)
    base = _base_name(subtype_name)

    stack_names = [_opt_name(domain, "stack", s) for s in stack]
    tech_hint = "、".join(stack_names) if stack_names else "由平台推荐"

    purpose_core = _clean_title(purpose) if purpose else ""
    if custom_title:
        title = custom_title
    elif purpose_core:
        ends = ("系统", "平台", "网站", "应用", "工具", "看板", "门户", "小程序")
        title = purpose_core if purpose_core.endswith(ends) else f"{purpose_core}的设计与实现"
    else:
        title = f"{base}的设计与实现"
    background = (
        f"{subtype_name}是一种常见的 Web 应用形态。本课题面向"
        f"「{purpose or base}」场景，界面定位为{beauty_name}，"
        f"技术栈倾向：{tech_hint}。"
    )
    problem = (
        f"如何设计并实现一个面向「{purpose or base}」的 {base}，"
        f"在达到{beauty_name}的界面与交互要求的同时，具备良好的可用性与可维护性，"
        f"并用实际运行截图验证其可用。"
    )
    objectives = [
        f"完成{purpose_core or base}的需求分析与整体架构设计",
        f"实现{purpose_core or base}的核心业务闭环（登记、查询与状态流转）",
        f"实现{base}的前端界面（{beauty_name}）与交互",
        f"实现{base}的后端服务与数据持久化",
        f"对系统进行功能测试，采集真实运行截图作为论文依据",
    ]
    keywords = [base]
    for term in _purpose_terms(purpose):
        if term not in keywords:
            keywords.append(term)
    for s in stack_names:
        name = _base_name(s)
        if name not in keywords:
            keywords.append(name)

    return {
        "id": _topic_id(domain.get("id", "web"), title),
        "title": title,
        "degree": answers.get("degree") or domain.get("default_degree", "本科"),
        "major": answers.get("major") or domain.get("default_major", "计算机科学与技术"),
        "keywords": keywords,
        "background": background,
        "problem": problem,
        "objectives": objectives,
        "constraints": {
            "weeks": 16,
            "budget_cny": 0,
            "hardware": ["普通 PC"],
            "software": stack_names or ["待定，由平台推荐"],
        },
        "evaluation": {"primary_metric": "功能完整度", "secondary_metric": "体验", "unit": "项"},
        "data_sources": [{"todo": "真实运行截图与测试结果由 runner 阶段采集"}],
        "wizard": {"domain": "web", "subtype": subtype, "beauty": beauty,
                   "purpose": purpose, "stack": stack},
    }


# --------------------------------------------------------------------------- #
# ic
# --------------------------------------------------------------------------- #
def _build_ic(domain: dict, answers: dict) -> dict:
    topic_area = answers.get("topic_area", "")
    arch = answers.get("architecture", "")
    protocols = answers.get("protocol") or []
    detail = (answers.get("detail") or "").strip()
    comps = answers.get("optimization_components") or []
    custom_title = (answers.get("title") or "").strip()

    area_name = _opt_name(domain, "topic_area", topic_area)
    arch_name = _opt_name(domain, "architecture", arch)
    area_base = _base_name(area_name)

    proto_names = [_opt_name(domain, "protocol", p) for p in protocols]

    comp_names = []
    comp_map = {c["id"]: c for c in domain.get("optimization_components", [])}
    for cid in comps:
        c = comp_map.get(cid)
        comp_names.append(c["name"] if c else cid)

    title = custom_title or f"基于{arch_name}微架构的{area_base}设计与实现"
    if detail and not custom_title:
        title = f"{title}（{detail}）"

    background = (
        f"{area_name}是数字集成电路设计的重要方向。本课题采用{arch_name}微架构实现，"
        f"涉及协议：{'、'.join(proto_names) if proto_names else '由平台推荐'}。"
        + (f"课题背景：{detail}。" if detail else "")
    )
    problem = (
        f"如何在给定的逻辑与功耗预算下，完成一个可综合、可验证的{area_base}，"
        f"采用{arch_name}微架构，并量化其时延、面积与功能正确性。"
    )
    objectives = [
        f"明确{area_base}的功能规格与{'、'.join(proto_names) if proto_names else '接口'}协议",
        f"完成{arch_name}微架构的 RTL 设计与数据通路实现",
    ]
    for cn in comp_names:
        objectives.append(f"实现并验证优化部件：{cn}")
    objectives += [
        "搭建验证平台，用仿真波形与资源报告量化指标",
        "采集综合/仿真截图作为论文依据",
    ]

    keywords = [area_base, arch_name] + [_base_name(p) for p in proto_names]
    keywords += [_base_name(c) for c in comp_names]

    return {
        "id": _topic_id(domain.get("id", "ic"), title),
        "title": title,
        "degree": answers.get("degree") or domain.get("default_degree", "本科"),
        "major": answers.get("major") or domain.get("default_major", "微电子科学与工程"),
        "keywords": keywords,
        "background": background,
        "problem": problem,
        "objectives": objectives,
        "constraints": {
            "weeks": 16,
            "budget_cny": 0,
            "hardware": ["开发板/FPGA 待定"],
            "software": ["开源 EDA 工具链"],
        },
        "evaluation": {"primary_metric": "latency", "secondary_metric": "area_lut", "unit": "周期"},
        "data_sources": [{"synthetic": "仿真激励与综合报告（runner 阶段生成）"}],
        "wizard": {"domain": "ic", "topic_area": topic_area, "architecture": arch,
                   "protocol": protocols, "optimization_components": comps, "detail": detail},
    }


# --------------------------------------------------------------------------- #
# other
# --------------------------------------------------------------------------- #
def _build_other(domain: dict, answers: dict) -> dict:
    title = (answers.get("title") or "").strip() or "自定义课题"
    desc = (answers.get("description") or "").strip()
    return {
        "id": _topic_id(domain.get("id", "other"), title),
        "title": title,
        "degree": answers.get("degree") or domain.get("default_degree", "本科"),
        "major": answers.get("major") or domain.get("default_major", "待定"),
        "keywords": [title],
        "background": desc,
        "problem": f"如何完成课题「{title}」的研究与实现，并形成可验证的成果。",
        "objectives": ["明确课题目标与方案", "完成核心实现", "验证并采集结果", "撰写论文"],
        "constraints": {"weeks": 16, "budget_cny": 0, "hardware": [], "software": []},
        "data_sources": [{"todo": "由 runner 阶段采集实际结果"}],
        "wizard": {"domain": "other", "title": title, "description": desc},
    }


_BUILDERS = {"web": _build_web, "ic": _build_ic, "other": _build_other}


def build_topic(domain_id: str, answers: dict) -> dict:
    """根据方向与向导答案生成 topic 配置 dict。

    返回的 dict 可直接 ``TopicCfg.model_validate``，并额外携带 ``wizard``
    字段记录用户选择。
    """
    if domain_id not in _BUILDERS:
        raise ConfigError(
            f"未知方向 '{domain_id}'；可选：{sorted(_BUILDERS.keys())}。"
        )
    domain = domains.load_domain(domain_id)
    topic = _BUILDERS[domain_id](domain, answers or {})
    topic["domain"] = domain_id  # 记录方向，供设计轨/论文轨按方向生成
    return topic
