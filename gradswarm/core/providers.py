"""模型提供方：手写 OpenAI 兼容 ``/chat/completions`` 调用。

约束（ARCHITECTURE.md §3/§6）：
- 只用 ``requests``，禁止 openai SDK，禁止引入新依赖；
- mock 档完全离线、确定性：由 seed+agent+prompt 哈希派生，正文不依赖 time/random；
- 429/5xx 重试 3 次，指数退避 1/2/4s；4xx 不重试；
- 缺 key / 缺 base_url 抛 ``ProviderError``，提示可执行；任何日志与异常里都不出现完整 key。
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import requests

from gradswarm.core.errors import ProviderError

#: 429 与 5xx 进入重试；4xx 直接失败不重试。
RETRY_STATUSES: set[int] = {429, *range(500, 600)}
BACKOFF_SECONDS: tuple[float, float, float] = (1.0, 2.0, 4.0)
MAX_ATTEMPTS = 3


@dataclass(frozen=True)
class ResolvedTier:
    """解析后的一档模型配置（已从环境变量取值、回填默认值）。"""

    provider: str
    base_url: str
    api_key: str
    model: str
    max_tokens: int


def resolve_tier(
    tier: Mapping[str, Any],
    env: Mapping[str, str],
    profile_name: str,
) -> ResolvedTier:
    """把 models.yaml 的一档配置解析成可调用的 ``ResolvedTier``。

    ``*_env`` 字段优先从 env 取值，缺省用 ``*_default``；base_url 缺失报错，
    需要 key 而 key 缺失时报错，提示里只写环境变量名，不写 key 本身。
    """
    provider = str(tier.get("provider", "openai_compatible"))
    base_url = env.get(str(tier.get("base_url_env", "")), "") or str(tier.get("base_url_default", ""))
    api_key = (
        env.get(str(tier.get("api_key_env", "")), "") or str(tier.get("api_key_default", "") or "")
    ).strip().strip('"').strip("'")
    model = env.get(str(tier.get("model_env", "")), "") or str(tier.get("model_default", ""))
    max_tokens = int(tier.get("max_tokens", 4096))

    if not base_url:
        base_url_env = tier.get("base_url_env")
        raise ProviderError(
            f"profile '{profile_name}' 缺少模型端点地址"
            + (f"（环境变量 {base_url_env} 未设置）" if base_url_env else "")
            + f"。修复：在 .env 填 {base_url_env}=<OpenAI 兼容端点地址>，或命令行加 --mock 先用离线模式跑通。"
        )
    key_env = tier.get("api_key_env")
    if provider == "openai_compatible" and key_env and not api_key:
        raise ProviderError(
            f"profile '{profile_name}' 缺少 API key（环境变量 {key_env} 未设置）。"
            f"修复：在 .env 填 {key_env}=<你的key>，或命令行加 --mock 先离线跑通；key 不会写入任何日志。"
        )
    if not model:
        raise ProviderError(
            f"profile '{profile_name}' 缺少模型名；请在 models.yaml 配 model_default，"
            f"或在 .env 设置 {tier.get('model_env', 'MODEL_ENV')}。"
        )
    # HTTP 请求头只能承载 ASCII（latin-1）；密钥里混入中文/全角符号时，requests 会在
    # 发请求前抛出 'latin-1' codec can't encode...，现场极易误判成网络问题，故提前拦截。
    if api_key and not api_key.isascii():
        raise ProviderError(
            f"profile '{profile_name}' 的 API key 含非 ASCII 字符（中文、全角标点等）。"
            f"HTTP 请求头只能放 ASCII，无法发出请求。"
            f"修复：打开 .env，把 {key_env or '对应的 key 变量'} 改成纯英文密钥（DeepSeek 形如 sk-xxxx），"
            f"不要带中文备注、引号或空格。"
        )
    return ResolvedTier(
        provider=provider,
        base_url=base_url.rstrip("/"),
        api_key=api_key,
        model=model,
        max_tokens=max_tokens,
    )


def mock_complete(
    *,
    seed: int,
    agent: str,
    system: str,
    messages: list[dict[str, Any]],
) -> str:
    """确定性离线输出：同一 seed+agent+prompt 哈希派生固定 JSON 文本。

    不调用 time/random，不读任何 key；时间戳字段由 agent 自己生成。
    """
    digest_payload = json.dumps(
        {"seed": seed, "agent": agent, "system": system, "messages": messages},
        ensure_ascii=False,
        sort_keys=True,
    )
    fingerprint = hashlib.sha256(digest_payload.encode("utf-8")).hexdigest()[:16]
    return json.dumps(
        {"mock": True, "agent": agent, "seed": seed, "fingerprint": fingerprint},
        ensure_ascii=False,
    )


def chat_completions(
    tier: ResolvedTier,
    *,
    agent: str,
    system: str,
    messages: list[dict[str, Any]],
    schema: dict[str, Any] | None,
    temperature: float,
) -> str:
    """调用 OpenAI 兼容 ``/chat/completions``（SSE 流式），返回拼接后的 assistant 文本。

    当前网络代理对大体积非流式响应会中途断连（ChunkedEncodingError），
    改用 stream 逐块读取可稳定拿到完整内容。
    """
    url = f"{tier.base_url}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if tier.api_key:
        headers["Authorization"] = f"Bearer {tier.api_key}"  # key 只进请求头，不进日志
    payload: dict[str, Any] = {
        "model": tier.model,
        "messages": [{"role": "system", "content": system}, *messages],
        "temperature": temperature,
        "max_tokens": tier.max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
        "reasoning_effort": "low",
    }
    if schema is not None:
        payload["response_format"] = {"type": "json_object"}

    response: requests.Response | None = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            response = requests.post(
                url, headers=headers, json=payload, timeout=120, stream=True
            )
        except requests.RequestException as exc:
            raise ProviderError(
                f"调用 {tier.provider}/{tier.model} 网络失败：{type(exc).__name__}；"
                "请检查网络连接，或加 --mock 离线跑通。"
            ) from exc

        status = response.status_code
        if status in RETRY_STATUSES:
            response.close()
            if attempt < MAX_ATTEMPTS - 1:
                time.sleep(BACKOFF_SECONDS[attempt])
                continue
            raise ProviderError(
                f"模型端点返回 {status}（限流/服务端错误），重试 {MAX_ATTEMPTS} 次仍失败；"
                "请稍后重试，或加 --mock 先用离线模式跑通。"
            )
        if 400 <= status < 500:
            hint = "API key 无效或已过期" if status in (401, 403) else "请求参数不被端点接受"
            detail = response.text[:200]
            response.close()
            raise ProviderError(
                f"模型端点返回 {status}（{hint}），4xx 不重试；{detail}；"
                "请核对 .env 里的端点/key/模型名。"
            )
        break

    assert response is not None
    content = ""
    usage = None
    try:
        for line in response.iter_lines():
            if not line:
                continue
            text = line.decode("utf-8", errors="ignore")
            if not text.startswith("data:"):
                continue
            data_text = text[5:].strip()
            if data_text == "[DONE]":
                break
            try:
                data = json.loads(data_text)
            except ValueError:
                continue
            if data.get("usage"):
                usage = data["usage"]
            choices = data.get("choices") or []
            if choices:
                piece = choices[0].get("delta", {}).get("content")
                if piece:
                    content += piece
    finally:
        response.close()

    # 用量留痕（只写本地文件，用于控制成本，不影响返回内容）
    try:
        if usage:
            usage_log = Path("runs/api_usage.jsonl")
            usage_log.parent.mkdir(parents=True, exist_ok=True)
            with usage_log.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(
                    {"agent": agent, "model": tier.model, "usage": usage},
                    ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001 - 监控失败不阻断主流程
        pass

    if not isinstance(content, str) or not content:
        raise ProviderError("流式响应未返回有效 content；请重试或加 --mock 离线跑通。")
    return content
