"""配置加载：.env、models.yaml、题目文件、profile 解析、论文模板配置。

本模块只做配置读取与校验，不触碰网络。所有缺失/非法配置抛
``ConfigError``，错误信息必须给出下一步可复制执行的动作。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from gradswarm.core.errors import ConfigError
from gradswarm.core.schema import TopicCfg

#: 仓库根目录（含 pyproject.toml 的目录）。
ROOT: Path = Path(__file__).resolve().parent.parent.parent


# --------------------------------------------------------------------------- env
def load_env(root: Path = ROOT) -> dict[str, str]:
    """解析 ``.env``（``KEY=VALUE``、``#`` 注释、去首尾引号）。

    真实环境变量优先：.env 里的键如果已经存在于 ``os.environ``，
    一律不覆盖。返回合并后的 key->value 字典。
    """
    env: dict[str, str] = dict(os.environ)
    env_file = root / ".env"
    if not env_file.exists():
        return env
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in env:  # 不覆盖已存在的真实环境变量
            env[key] = value
    return env


# --------------------------------------------------------------------------- models
def load_models_cfg(root: Path = ROOT) -> dict[str, Any]:
    """读取 ``config/models.yaml``；文件缺失/非法时抛 ``ConfigError``。"""
    path = root / "config" / "models.yaml"
    if not path.exists():
        raise ConfigError(
            f"找不到模型配置 {path}；请确认仓库完整，或先在 config/models.yaml 里定义 default_profile。"
        )
    try:
        cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"models.yaml 解析失败：{exc}；请检查 YAML 缩进后重试。") from exc
    if not isinstance(cfg, dict):
        raise ConfigError("models.yaml 顶层必须是映射（profiles/default_profile）。")
    cfg.setdefault("profiles", {})
    cfg.setdefault("default_profile", "mock")
    return cfg


# --------------------------------------------------------------------------- topic
def _read_structured(path: Path) -> dict[str, Any]:
    suffix = path.suffix.lower()
    if suffix == ".json":
        return json.loads(path.read_text(encoding="utf-8"))
    if suffix in (".yaml", ".yml"):
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    raise ConfigError(
        f"题目文件 {path} 后缀不支持：仅支持 .yaml/.yml/.json；请改传 config/topics/ 下的题目文件。"
    )


def load_topic(path: str | Path) -> TopicCfg:
    """加载题目配置。

    既接受文件路径（``.yaml/.yml/.json``），也接受 topic id：
    id 会在 ``config/topics/<id>.yaml``（或 ``.yml``）下查找。
    校验失败抛 ``ConfigError`` 并指出具体字段。
    """
    candidate = Path(path)
    if not candidate.suffix:  # 视为 topic id
        found: Path | None = None
        for ext in (".yaml", ".yml"):
            probe = ROOT / "config" / "topics" / f"{path}{ext}"
            if probe.exists():
                found = probe
                break
        if found is None:
            available = sorted(p.stem for p in (ROOT / "config" / "topics").glob("*.*"))
            raise ConfigError(
                f"找不到题目 id '{path}'；可选题目：{available}。"
                "用法：python -m gradswarm init --topic <题目id 或 yaml 路径> --run-dir <目录>"
            )
        candidate = found
    if not candidate.exists():
        raise ConfigError(
            f"题目文件 {candidate} 不存在；请先执行 python -m gradswarm init --topic config/topics/demo_airq.yaml --run-dir <目录>"
        )
    try:
        data = _read_structured(candidate)
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        raise ConfigError(f"题目文件 {candidate} 解析失败：{exc}；请检查 YAML/JSON 格式。") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"题目文件 {candidate} 顶层必须是映射。")
    try:
        topic = TopicCfg.model_validate(data)
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in exc.errors()
        )
        raise ConfigError(f"题目文件 {candidate} 校验失败：{details}") from exc
    # 兼容旧版题目文件：domain 曾记录在 wizard.domain 下，顶层缺失时自动回填，
    # 避免设计轨/论文轨因 domain 为空而退回 demo 分支。
    if not topic.domain:
        wizard_domain = (data.get("wizard") or {}).get("domain")
        if wizard_domain in ("web", "ic", "other"):
            topic.domain = wizard_domain
    return topic


# --------------------------------------------------------------------------- profile
def resolve_profile(
    cfg: dict[str, Any],
    env: dict[str, str],
    cli_profile: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """解析生效 profile。

    优先级：CLI ``--profile`` > 环境变量 ``GRADSWARM_PROFILE`` >
    ``models.yaml`` 的 ``default_profile``。返回 ``(name, profile_dict)``；
    name 不存在时抛 ``ConfigError`` 并列出可选项。
    """
    profiles = cfg.get("profiles") or {}
    name = cli_profile or env.get("GRADSWARM_PROFILE") or cfg.get("default_profile") or "mock"
    if name not in profiles:
        available = sorted(profiles.keys())
        raise ConfigError(
            f"profile '{name}' 不存在；可选：{available}。"
            "修复：在 .env 设 GRADSWARM_PROFILE=mock，或命令行加 --profile mock 先离线跑通。"
        )
    return name, dict(profiles[name])


# --------------------------------------------------------------------------- thesis template
def load_profile_cfg(root: Path = ROOT, name: str | None = None) -> dict[str, Any]:
    """读取论文模板插件配置 ``templates/thesis/<name>/template.yaml``。

    name 缺省时取环境变量 ``GRADSWARM_SCHOOL_TEMPLATE``，再缺省 ``generic``。
    文件不存在时返回 ``{"source": "fallback:generic"}``（A3 渲染层据此回落通用模板）。
    """
    template_name = name or os.environ.get("GRADSWARM_SCHOOL_TEMPLATE") or "generic"
    template_file = root / "templates" / "thesis" / template_name / "template.yaml"
    if not template_file.exists():
        return {"source": "fallback:generic"}
    try:
        data = yaml.safe_load(template_file.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"论文模板 {template_file} 解析失败：{exc}；请检查 YAML 格式。") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"论文模板 {template_file} 顶层必须是映射。")
    data.setdefault("source", template_name)
    return data
