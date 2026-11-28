"""选题引导：方向大类与方向配置加载（config/domains/）。

职责：
- ``list_domains()``  返回方向大类清单（用于向导第一步）。
- ``load_domain(id)`` 返回某方向的完整引导配置（分步表单 + 优化部件 + skill 约束）。
- ``render_skill_prompt(id)`` 把该方向已启用的 skill 规则渲染成 prompt 片段，
  供 orchestrator / agent 注入系统提示，约束 AI 行为。

本模块只读配置、不碰网络；非法配置抛 ``ConfigError`` 并给出可执行提示。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from gradswarm.core.config import ROOT
from gradswarm.core.errors import ConfigError

DOMAINS_DIR = ROOT / "config" / "domains"
SKILLS_DIR = ROOT / "config" / "skills"


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"找不到配置文件 {path}；请确认仓库完整。")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"配置文件 {path} 解析失败：{exc}；请检查 YAML 缩进。") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"配置文件 {path} 顶层必须是映射。")
    return data


def list_domains() -> list[dict[str, Any]]:
    """返回方向大类清单（不含向导细节，仅用于第一步展示）。"""
    data = _read_yaml(DOMAINS_DIR / "domains.yaml")
    domains = data.get("domains") or []
    result: list[dict[str, Any]] = []
    for d in domains:
        if not isinstance(d, dict):
            continue
        result.append({
            "id": d.get("id"),
            "name": d.get("name"),
            "short": d.get("short", d.get("name", "")),
            "description": d.get("description", ""),
            "stages_hint": d.get("stages_hint", []),
        })
    return result


def load_domain(domain_id: str) -> dict[str, Any]:
    """返回某方向的完整引导配置：wizard 步骤、优化部件、skill 约束、默认专业/学位。"""
    cfg = _read_yaml(DOMAINS_DIR / f"{domain_id}.yaml")
    if cfg.get("id") != domain_id:
        raise ConfigError(
            f"方向配置 {domain_id}.yaml 内的 id 与请求不一致（{cfg.get('id')}）；请检查文件。"
        )
    # 兼容：允许 domains.yaml 里登记了 config_file 但文件里 id 不同的情况由上层兜底
    return cfg


def load_skill_catalog() -> dict[str, Any]:
    """返回全局 skill 库（categories + skills）。"""
    return _read_yaml(SKILLS_DIR / "schema.yaml")


def list_domain_skills(domain_id: str) -> list[dict[str, Any]]:
    """返回某方向声明（内联）的 skill 约束列表。"""
    cfg = load_domain(domain_id)
    return list(cfg.get("skills") or [])


def render_skill_prompt(domain_id: str) -> str:
    """把某方向已启用的 skill 规则渲染成 prompt 片段。

    无启用规则时返回空字符串（调用方应跳过注入）。
    规则为空（占位阶段）时同样返回空字符串，但保留结构以备后续填充。
    """
    rules: list[str] = []
    for skill in list_domain_skills(domain_id):
        if not skill.get("enabled"):
            continue
        for r in skill.get("rules") or []:
            if isinstance(r, str) and r.strip():
                rules.append(f"- {r.strip()}")
    if not rules:
        return ""
    header = "请严格遵循以下约束（来自选题阶段启用的 skill）："
    return header + "\n" + "\n".join(rules)
