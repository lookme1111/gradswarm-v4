"""模型配置管理（参照 ARTEX 的「系统 → LLM」页设计）。

把「接入 API 让 AI 真正运行」这件事做成一等公民：

- ``list_profiles()``      —— 返回所有 profile 的安全快照：key 只回后 4 位（掩码），
                            绝不回完整密钥；同时给出「是否已配置 / 是否激活」。
- ``save_profile()``       —— 把某个 profile 的 base_url / api_key / model 写回 ``.env``，
                            复用 models.yaml 里声明的 ``*_env`` 变量名，不落进 JSON/YAML。
- ``test_profile()``       —— 复用 ``providers.chat_completions`` 发一条最小 ping，
                            返回是否连通 + 延迟；缺 key / 网络错 / 4xx 一律优雅降级。
- ``set_default_profile()``—— 写 ``GRADSWARM_PROFILE`` 到 ``.env``，即「设为激活」。

安全约定（与 providers.py 一致）：
- key 只在请求头里出现，任何返回值 / 日志里只出现掩码；
- ``.env`` 写回保留注释、空行与其它键，只增删目标键；
- mock profile 无需 key，测试时直接判定为「可用（离线）」。
"""
from __future__ import annotations

import dataclasses
import time
from pathlib import Path
from typing import Any

from gradswarm.core.config import ROOT, load_env, load_models_cfg, resolve_profile
from gradswarm.core.errors import ConfigError, ProviderError
from gradswarm.core.providers import chat_completions, resolve_tier

#: profile 名的友好显示名（用于前端卡片标题）。
PROFILE_LABELS: dict[str, str] = {
    "mock": "离线 Mock（零成本）",
    "gemini_free": "Gemini（免费层）",
    "groq_free": "Groq（免费层）",
    "ollama": "Ollama（本地）",
    "openai_any": "OpenAI 兼容端点",
}

#: 本地免密钥 profile（如 Ollama），无需 API key，也不应把占位 key 当「已配置」。
KEYLESS_PROFILES: set[str] = {"ollama"}


def _mask_key(key: str) -> str:
    """返回 key 的掩码形式：只暴露后 4 位，其余打码。空串返回空串。"""
    if not key:
        return ""
    if len(key) <= 4:
        return "****"
    return "****" + key[-4:]


def _quote_env_value(value: str) -> str:
    """给 .env 值加引号（含空格 / # / 引号时），保证 round-trip 可解析。"""
    if any(ch in value for ch in (' ', '#', '"', "'", '=')):
        return '"' + value.replace('"', '\\"') + '"'
    return value


def _read_dotenv_lines(root: Path = ROOT) -> list[str]:
    env_file = root / ".env"
    if not env_file.exists():
        return []
    return env_file.read_text(encoding="utf-8").splitlines()


def _update_env_file(updates: dict[str, str], root: Path = ROOT) -> dict[str, str]:
    """把 ``updates`` 里的键写回 ``.env``，保留注释/空行/其它键；返回更新后的 env。"""
    lines = _read_dotenv_lines(root)
    index: dict[str, int] = {}
    for i, line in enumerate(lines):
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k = s.split("=", 1)[0].strip()
        index[k] = i
    for key, value in updates.items():
        newline = f"{key}={_quote_env_value(value)}"
        if key in index:
            lines[index[key]] = newline
        else:
            lines.append(newline)
    text = "\n".join(lines)
    if text and not text.endswith("\n"):
        text += "\n"
    env_file = root / ".env"
    env_file.write_text(text, encoding="utf-8")
    return load_env(root)


# --------------------------------------------------------------------------- #
# 快照 / 读取
# --------------------------------------------------------------------------- #
def _active_profile_name(cfg: dict[str, Any], env: dict[str, str]) -> str:
    """当前生效 profile 名（不抛错，缺失时回退 mock）。"""
    name = env.get("GRADSWARM_PROFILE") or cfg.get("default_profile") or "mock"
    if name not in (cfg.get("profiles") or {}):
        name = cfg.get("default_profile") or "mock"
    return name


def list_profiles(root: Path = ROOT) -> dict[str, Any]:
    """返回模型配置总览：默认 profile + 每个 profile 的安全快照。"""
    cfg = load_models_cfg(root)
    env = load_env(root)
    active = _active_profile_name(cfg, env)
    profiles = cfg.get("profiles") or {}

    out: list[dict[str, Any]] = []
    for name, prof in profiles.items():
        prof = dict(prof)
        is_mock = bool(prof.get("is_mock", False))
        tiers = prof.get("tiers") or {}
        main = dict(tiers.get("main") or {})
        base_url_env = str(main.get("base_url_env", ""))
        api_key_env = str(main.get("api_key_env", ""))
        model_env = str(main.get("model_env", ""))

        base_url = env.get(base_url_env, "") or str(main.get("base_url_default", ""))
        model = env.get(model_env, "") or str(main.get("model_default", ""))
        api_key = env.get(api_key_env, "") or str(main.get("api_key_default", "") or "")
        keyless = name in KEYLESS_PROFILES

        out.append({
            "name": name,
            "label": PROFILE_LABELS.get(name, name),
            "provider": str(main.get("provider", "openai_compatible")),
            "is_mock": is_mock,
            "keyless": keyless,
            "model": model,
            "model_default": str(main.get("model_default", "")),
            "base_url": base_url,
            "base_url_env": base_url_env,
            "api_key_env": api_key_env,
            "model_env": model_env,
            "key_configured": (not keyless) and bool(api_key),
            "key_masked": "" if keyless else _mask_key(api_key),
            "active": name == active,
        })

    return {
        "default_profile": active,
        "profiles": out,
    }


# --------------------------------------------------------------------------- #
# 保存 / 激活
# --------------------------------------------------------------------------- #
def _env_names_for_profile(name: str, root: Path = ROOT) -> tuple[str, str, str]:
    """返回 (base_url_env, api_key_env, model_env)；mock 或无声明时抛 ConfigError。"""
    cfg = load_models_cfg(root)
    profiles = cfg.get("profiles") or {}
    prof = dict(profiles.get(name) or {})
    if not prof:
        raise ConfigError(
            f"profile '{name}' 不存在；可选：{sorted(profiles.keys())}。"
        )
    if prof.get("is_mock"):
        raise ConfigError("mock profile 无需配置 API，不能保存密钥。")
    main = dict((prof.get("tiers") or {}).get("main") or {})
    base_url_env = str(main.get("base_url_env", ""))
    api_key_env = str(main.get("api_key_env", ""))
    model_env = str(main.get("model_env", ""))
    if not api_key_env:
        raise ConfigError(
            f"profile '{name}' 未在 models.yaml 声明 api_key_env，无法保存密钥；"
            "请改用 openai_any（OPENAI_*）等已声明变量的 profile。"
        )
    return base_url_env, api_key_env, model_env


def save_profile(
    name: str,
    *,
    base_url: str = "",
    api_key: str = "",
    model: str = "",
    root: Path = ROOT,
) -> dict[str, Any]:
    """保存 profile 的 base_url / api_key / model 到 .env。

    传入空串的字段表示「不修改」，不会清空已有值；传 ``api_key="__CLEAR__"``
    可显式清空密钥。
    """
    base_url_env, api_key_env, model_env = _env_names_for_profile(name, root)
    updates: dict[str, str] = {}
    if base_url:
        updates[base_url_env] = base_url
    if model:
        updates[model_env] = model
    if api_key == "__CLEAR__":
        updates[api_key_env] = ""
    elif api_key:
        updates[api_key_env] = api_key
    if updates:
        _update_env_file(updates, root)
    return list_profiles(root)


def set_default_profile(name: str, root: Path = ROOT) -> dict[str, Any]:
    """设为激活：写 ``GRADSWARM_PROFILE`` 到 .env。"""
    cfg = load_models_cfg(root)
    if name not in (cfg.get("profiles") or {}):
        raise ConfigError(
            f"profile '{name}' 不存在；可选：{sorted((cfg.get('profiles') or {}).keys())}。"
        )
    _update_env_file({"GRADSWARM_PROFILE": name}, root)
    return list_profiles(root)


# --------------------------------------------------------------------------- #
# 未保存配置的即时探测（Cherry Studio 式「填完先测，测通再存」）
# --------------------------------------------------------------------------- #
def _resolve_raw(base_url: str, api_key: str, model: str) -> Any:
    """把临时输入的 base_url / key / model 组装成 ResolvedTier（不读 .env）。"""
    tier = {
        "provider": "openai_compatible",
        "base_url_env": "PROBE_BASE_URL",
        "api_key_env": "PROBE_API_KEY",
        "model_env": "PROBE_MODEL",
        "base_url_default": base_url.strip(),
        "model_default": model.strip(),
        "max_tokens": 8192,
    }
    env = {
        "PROBE_BASE_URL": base_url.strip(),
        "PROBE_API_KEY": api_key.strip(),
        "PROBE_MODEL": model.strip(),
    }
    return resolve_tier(tier, env, "probe")


def probe_profile(
    *, base_url: str, api_key: str, model: str, timeout: float = 25.0
) -> dict[str, Any]:
    """用「还没保存」的参数直接发一次 ping，让用户在保存前就知道能不能用。"""
    try:
        resolved = _resolve_raw(base_url, api_key, model)
    except ProviderError as exc:
        return {"ok": False, "error": str(exc)}
    resolved = dataclasses.replace(resolved, max_tokens=16)
    t0 = time.time()
    try:
        reply = chat_completions(
            resolved,
            agent="models-probe",
            system="你是一个连通性测试助手，只回复 OK 两个字母。",
            messages=[{"role": "user", "content": "ping"}],
            schema=None,
            temperature=0,
        )
        return {
            "ok": True,
            "model": resolved.model,
            "base_url": resolved.base_url,
            "latency_ms": round((time.time() - t0) * 1000, 1),
            "reply": (reply or "").strip()[:80],
        }
    except ProviderError as exc:
        return {"ok": False, "model": resolved.model,
                "latency_ms": round((time.time() - t0) * 1000, 1), "error": str(exc)}
    except Exception as exc:  # noqa: BLE001
        detail = str(exc)
        if "latin-1" in detail or "codec can't encode" in detail:
            detail = "请求头含非 ASCII 字符；请检查 key 是否纯英文。"
        return {"ok": False, "model": resolved.model,
                "latency_ms": round((time.time() - t0) * 1000, 1),
                "error": f"{type(exc).__name__}: {detail}"}


def remote_models(*, base_url: str, api_key: str, timeout: float = 20.0) -> dict[str, Any]:
    """调用 ``GET {base_url}/models`` 拉取该端点真实可用的模型 id 列表。

    这是 Cherry Studio / Dify 里「获取模型列表」的同款能力：避免用户手打模型名，
    也顺手验证了端点与 key 是否匹配（401/404 会直接体现出来）。
    """
    import json
    from urllib.error import HTTPError, URLError
    from urllib.request import Request, urlopen

    base = base_url.strip().rstrip("/")
    if not base:
        return {"ok": False, "models": [], "error": "端点地址为空"}
    headers = {"Accept": "application/json", "User-Agent": "gradswarm/1.0"}
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"

    last_error = ""
    # 不同厂商的 models 路径不一致：DeepSeek/OpenAI 走 /v1/models，有些网关直接 /models。
    for url in (f"{base}/v1/models", f"{base}/models"):
        if base.endswith("/v1") and url.endswith("/v1/v1/models"):
            continue
        try:
            with urlopen(Request(url, headers=headers), timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8", "replace"))
            break
        except HTTPError as exc:
            hint = {401: "key 无效或未授权", 403: "key 无权访问该端点", 404: "该端点没有 /models 接口"}.get(
                exc.code, f"HTTP {exc.code}"
            )
            last_error = f"{hint}（{url}）"
        except URLError as exc:
            last_error = f"网络不可达：{exc.reason}（{url}）"
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"
    else:
        return {"ok": False, "models": [], "error": last_error}

    items = payload.get("data") if isinstance(payload, dict) else payload
    ids: list[str] = []
    if isinstance(items, list):
        for it in items:
            if isinstance(it, dict):
                mid = it.get("id") or it.get("name") or it.get("model")
                if mid:
                    ids.append(str(mid))
            elif isinstance(it, str):
                ids.append(it)
    ids = sorted(dict.fromkeys(ids))
    return {"ok": True, "models": ids, "count": len(ids), "url": url}


# --------------------------------------------------------------------------- #
# 连通性测试
# --------------------------------------------------------------------------- #
def test_profile(name: str, root: Path = ROOT, timeout: float = 25.0) -> dict[str, Any]:
    """测试 profile 能否真正连通：复用 chat_completions 发一条最小 ping。

    返回 ``{ok, mock, model, latency_ms, reply?, error?}``；任何失败都优雅降级，
    错误信息给出可执行提示（填 key / 换端点 / 检查网络），绝不抛异常。
    """
    cfg = load_models_cfg(root)
    env = load_env(root)
    try:
        pname, prof = resolve_profile(cfg, env, name)
    except ConfigError as exc:
        return {"ok": False, "error": str(exc)}

    if prof.get("is_mock"):
        return {"ok": True, "mock": True, "note": "mock 无需 API，离线可用"}

    main = dict((prof.get("tiers") or {}).get("main") or {})
    try:
        resolved = resolve_tier(main, env, pname)
    except ProviderError as exc:
        return {"ok": False, "mock": False, "error": str(exc)}

    # 连通性测试用最小 max_tokens，避免部分端点对超大 max_tokens 报 400。
    resolved = dataclasses.replace(resolved, max_tokens=16)
    t0 = time.time()
    try:
        reply = chat_completions(
            resolved,
            agent="models-test",
            system="你是一个连通性测试助手，只回复 OK 两个字母。",
            messages=[{"role": "user", "content": "ping"}],
            schema=None,
            temperature=0,
        )
        return {
            "ok": True,
            "mock": False,
            "model": resolved.model,
            "latency_ms": round((time.time() - t0) * 1000, 1),
            "reply": (reply or "").strip()[:80],
        }
    except ProviderError as exc:
        return {
            "ok": False,
            "mock": False,
            "model": resolved.model,
            "latency_ms": round((time.time() - t0) * 1000, 1),
            "error": str(exc),
        }
    except Exception as exc:  # noqa: BLE001 - 连通性测试不允许抛异常到前端
        # 例如 urllib3 在编码请求头时抛出的 UnicodeEncodeError（'latin-1' codec ...），
        # 它不属于 ProviderError，这里统一兜底成一条可读提示。
        detail = str(exc)
        if "latin-1" in detail or "codec can't encode" in detail:
            detail = (
                "请求头含非 ASCII 字符（API key 或端点里混入中文）；"
                "请检查 .env 的 key 是否为纯英文。"
            )
        return {
            "ok": False,
            "mock": False,
            "model": resolved.model,
            "latency_ms": round((time.time() - t0) * 1000, 1),
            "error": f"{type(exc).__name__}: {detail}",
        }
