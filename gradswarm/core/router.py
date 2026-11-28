"""ModelRouter：按 profile+tier 选提供方，对 agent 屏蔽 mock/live 差异。

live 模式把 pydantic 生成的 JSON schema 以
``response_format={"type": "json_object"}`` 传给兼容端点。
"""
from __future__ import annotations

from typing import Any

from gradswarm.core.config import load_env
from gradswarm.core.errors import ProviderError
from gradswarm.core.providers import chat_completions, mock_complete, resolve_tier


class ModelRouter:
    """根据 ``config/models.yaml`` 的 profile 路由模型调用。"""

    def __init__(self, models_cfg: dict[str, Any], profile: str | None = None):
        self._cfg = models_cfg or {}
        profiles = self._cfg.get("profiles") or {}
        self._profile_name = profile or self._cfg.get("default_profile") or "mock"
        self._profile: dict[str, Any] = dict(profiles.get(self._profile_name) or {})
        self._env: dict[str, str] = load_env()  # 真实环境变量优先，.env 补齐缺失项
        try:
            self._seed = int(self._env.get("GRADSWARM_SEED", "42"))
        except ValueError:
            self._seed = 42

    @property
    def is_mock(self) -> bool:
        return bool(self._profile.get("is_mock", False))

    # ------------------------------------------------------------------ internal
    def _tier_cfg(self, tier: str) -> dict[str, Any]:
        tiers = self._profile.get("tiers") or {}
        if tier not in tiers:
            raise ProviderError(
                f"profile '{self._profile_name}' 没有 '{tier}' 档配置；"
                "请在 config/models.yaml 的对应 profile.tiers 里补齐，或切回 --profile mock。"
            )
        return dict(tiers[tier])

    # ------------------------------------------------------------------- public
    def complete(
        self,
        *,
        agent: str,
        system: str,
        messages: list[dict[str, Any]],
        schema: dict[str, Any] | None = None,
        temperature: float = 0.2,
        tier: str = "main",
    ) -> str:
        """返回模型文本（live 为端点原文，mock 为确定性 JSON 字符串）。"""
        if self.is_mock:
            return mock_complete(
                seed=self._seed, agent=agent, system=system, messages=messages
            )
        tier_cfg = self._tier_cfg(tier)
        resolved = resolve_tier(tier_cfg, self._env, self._profile_name)
        return chat_completions(
            resolved,
            agent=agent,
            system=system,
            messages=messages,
            schema=schema,
            temperature=temperature,
        )

    def info(self) -> dict[str, Any]:
        """路由信息快照（不触发联网、不因缺 key 报错）。"""
        tiers_raw = self._profile.get("tiers") or {}
        tiers: dict[str, Any] = {}
        main: dict[str, Any] = {}
        for name, t in tiers_raw.items():
            t = dict(t)
            tiers[name] = {
                "provider": t.get("provider"),
                "model": t.get("model_default"),
            }
            if name == "main":
                main = t
        base_url = ""
        if main:
            base_url = self._env.get(str(main.get("base_url_env", "")), "") or str(
                main.get("base_url_default", "") or ""
            )
        return {
            "profile": self._profile_name,
            "provider": main.get("provider"),
            "model": main.get("model_default"),
            "base_url": base_url or None,
            "is_mock": self.is_mock,
            "tiers": tiers,
        }
