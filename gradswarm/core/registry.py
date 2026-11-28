"""技能 / 智能体注册表：界面可增删改，落盘 ``config/runtime/registry.json``。

设计取舍：
- 内置条目来自 ``config/domains/*.yaml`` 与八个固定 stage，首次运行自动种子化；
  内置条目不可删除，只能启停与编辑，避免误删后整条链路失配。
- 用户新建的条目与内置条目同构，同样参与 ``enabled_prompt()`` 的提示词注入，
  也就是说“在界面上勾上”是真的会改变生成结果，不是纯展示。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from gradswarm.core.config import ROOT

REGISTRY_PATH = ROOT / "config" / "runtime" / "registry.json"
DOMAINS_DIR = ROOT / "config" / "domains"

DOMAIN_CHOICES = ("any", "web", "ic", "other")

#: 与 webapp / orchestrator 的 stage 顺序保持一致
DEFAULT_AGENTS: list[dict[str, Any]] = [
    ("scope", "选题解构", "把题目拆成范围内/范围外交付物、交付清单与风险", "设计轨"),
    ("survey", "调研综述", "调研同类方案、指标口径与可复用数据源", "设计轨"),
    ("architect", "架构设计", "给出模块划分、接口契约、指标与实验计划", "设计轨"),
    ("builder", "工程生成", "生成可运行工程代码与配置", "设计轨"),
    ("runner", "实验执行", "跑通实验、采集指标、截取真实证据", "设计轨"),
    ("writer", "论文撰写", "只写 thesis.*，每条论断必须挂 claim 溯源", "论文轨"),
    ("reviewer", "自审", "按学位论文规范挑毛病，产出阻塞项", "论文轨"),
    ("defender", "答辩准备", "生成答辩问题与要点，覆盖实现与指标", "论文轨"),
]


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def _seed_skills() -> list[dict[str, Any]]:
    skills: list[dict[str, Any]] = []
    for domain in ("web", "ic", "other"):
        cfg = _read_yaml(DOMAINS_DIR / f"{domain}.yaml")
        for item in cfg.get("skills") or []:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            skills.append({
                "id": str(item["id"]),
                "name": item.get("name") or item["id"],
                "description": item.get("description") or "",
                "domain": domain,
                "rules": [r for r in (item.get("rules") or []) if isinstance(r, str)],
                "enabled": bool(item.get("enabled", True)),
                "builtin": True,
            })
    return skills


def _seed() -> dict[str, Any]:
    return {
        "skills": _seed_skills(),
        "agents": [
            {
                "id": sid,
                "name": name,
                "description": desc,
                "track": track,
                "model_profile": "",
                "skills": [],
                "system_prompt": "",
                "enabled": True,
                "builtin": True,
            }
            for sid, name, desc, track in DEFAULT_AGENTS
        ],
    }


def _normalize(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        data = {}
    data.setdefault("skills", [])
    data.setdefault("agents", [])
    if not data["skills"] and not data["agents"]:
        data = _seed()
    return data


def load() -> dict[str, Any]:
    """读取注册表；文件不存在时用内置配置种子化并落盘。"""
    if not REGISTRY_PATH.exists():
        data = _seed()
        save(data)
        return data
    try:
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        data = _seed()
    return _normalize(data)


def save(data: dict[str, Any]) -> None:
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _slug(text: str, fallback: str) -> str:
    text = (text or "").strip().lower()
    slug = re.sub(r"[^a-z0-9_]+", "_", text).strip("_")
    return slug or fallback


def _as_rule_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [line.strip(" -•\t") for line in value.splitlines() if line.strip()]
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return []


# --------------------------------------------------------------------------- #
# skills
# --------------------------------------------------------------------------- #

def save_skill(body: dict[str, Any]) -> dict[str, Any]:
    """新增或更新一条技能；``name`` 必填，``id`` 缺省时按名称生成。"""
    data = load()
    name = str(body.get("name") or "").strip()
    if not name:
        raise ValueError("技能名称不能为空")
    sid = str(body.get("id") or "").strip()
    if not sid:
        sid = _slug(name, f"skill_{len(data['skills']) + 1}")
        existing = {s["id"] for s in data["skills"]}
        while sid in existing:
            sid = f"{sid}_1"
    domain = str(body.get("domain") or "any").strip()
    if domain not in DOMAIN_CHOICES:
        raise ValueError(f"domain 只能是 {', '.join(DOMAIN_CHOICES)}")

    item = {
        "id": sid,
        "name": name,
        "description": str(body.get("description") or "").strip(),
        "domain": domain,
        "rules": _as_rule_list(body.get("rules")),
        "enabled": bool(body.get("enabled", True)),
    }
    for i, old in enumerate(data["skills"]):
        if old["id"] == sid:
            item["builtin"] = bool(old.get("builtin"))
            data["skills"][i] = {**old, **item}
            break
    else:
        item["builtin"] = False
        data["skills"].append(item)
    save(data)
    return {"ok": True, "skill": item, **data}


def delete_skill(sid: str) -> dict[str, Any]:
    data = load()
    target = next((s for s in data["skills"] if s["id"] == sid), None)
    if target is None:
        raise ValueError("技能不存在")
    if target.get("builtin"):
        raise ValueError("内置技能不能删除，可以关闭启用开关")
    data["skills"] = [s for s in data["skills"] if s["id"] != sid]
    save(data)
    return {"ok": True, **data}


# --------------------------------------------------------------------------- #
# agents
# --------------------------------------------------------------------------- #

def save_agent(body: dict[str, Any]) -> dict[str, Any]:
    data = load()
    name = str(body.get("name") or "").strip()
    if not name:
        raise ValueError("智能体名称不能为空")
    aid = str(body.get("id") or "").strip()
    if not aid:
        aid = _slug(name, f"agent_{len(data['agents']) + 1}")
        existing = {a["id"] for a in data["agents"]}
        while aid in existing:
            aid = f"{aid}_1"
    skills = body.get("skills") or []
    if isinstance(skills, str):
        skills = [s.strip() for s in skills.split(",") if s.strip()]
    item = {
        "id": aid,
        "name": name,
        "description": str(body.get("description") or "").strip(),
        "track": str(body.get("track") or "设计轨"),
        "model_profile": str(body.get("model_profile") or "").strip(),
        "skills": [str(s) for s in skills],
        "system_prompt": str(body.get("system_prompt") or "").strip(),
        "enabled": bool(body.get("enabled", True)),
    }
    for i, old in enumerate(data["agents"]):
        if old["id"] == aid:
            item["builtin"] = bool(old.get("builtin"))
            data["agents"][i] = {**old, **item}
            break
    else:
        item["builtin"] = False
        data["agents"].append(item)
    save(data)
    return {"ok": True, "agent": item, **data}


def delete_agent(aid: str) -> dict[str, Any]:
    data = load()
    target = next((a for a in data["agents"] if a["id"] == aid), None)
    if target is None:
        raise ValueError("智能体不存在")
    if target.get("builtin"):
        raise ValueError("内置智能体不能删除，可以关闭启用开关")
    data["agents"] = [a for a in data["agents"] if a["id"] != aid]
    save(data)
    return {"ok": True, **data}


# --------------------------------------------------------------------------- #
# 提示词注入
# --------------------------------------------------------------------------- #

def enabled_prompt(domain: str = "", agent_id: str = "") -> str:
    """把匹配方向的已启用技能、以及当前 stage 对应智能体的自定义提示渲染成片段。

    ``agent_id`` 只取同 stage 的那一条，避免把「答辩智能体」的设定塞进「代码生成」。
    """
    data = load()
    rules: list[str] = []
    for skill in data["skills"]:
        if not skill.get("enabled"):
            continue
        if domain and skill.get("domain") not in ("any", domain):
            continue
        for r in skill.get("rules") or []:
            rules.append(f"- [{skill.get('name')}] {r}")
    if agent_id:
        for agent in data["agents"]:
            if agent.get("id") != agent_id:
                continue
            if not agent.get("enabled"):
                continue
            if agent.get("system_prompt"):
                rules.append(f"- [{agent.get('name')}] {agent['system_prompt']}")
    if not rules:
        return ""
    return "请严格遵循以下约束（来自技能/智能体注册表）：\n" + "\n".join(rules)
