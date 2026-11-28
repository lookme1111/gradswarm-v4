"""ModelRouter 单元测试：mock 确定性离线；live 缺配置抛可执行错误且不联网。"""
from __future__ import annotations

import json

import pytest

from gradswarm.core.errors import ProviderError
from gradswarm.core.router import ModelRouter

MOCK_CFG = {
    "default_profile": "mock",
    "profiles": {
        "mock": {
            "is_mock": True,
            "tiers": {
                "main": {"provider": "mock", "model": "mock-main"},
                "cheap": {"provider": "mock", "model": "mock-cheap"},
            },
        }
    },
}

LIVE_CFG = {
    "default_profile": "live",
    "profiles": {
        "live": {
            "is_mock": False,
            "tiers": {
                "main": {
                    "provider": "openai_compatible",
                    "base_url_env": "TEST_BASE_URL_XYZ",
                    "api_key_env": "TEST_API_KEY_XYZ",
                    "model_env": "TEST_MODEL_XYZ",
                    "model_default": "demo-model",
                    "max_tokens": 1024,
                }
            },
        }
    },
}


def test_mock_is_offline_and_deterministic() -> None:
    router = ModelRouter(MOCK_CFG)
    assert router.is_mock is True
    messages = [{"role": "user", "content": "你好"}]
    out1 = router.complete(agent="scope", system="sys", messages=messages)
    out2 = router.complete(agent="scope", system="sys", messages=messages)
    assert out1 == out2  # 同 seed+agent+prompt 字节级稳定

    body1 = json.loads(out1)
    body2 = json.loads(router.complete(
        agent="scope", system="sys", messages=[{"role": "user", "content": "别的问题"}]
    ))
    assert body1["fingerprint"] != body2["fingerprint"]
    assert body1["mock"] is True


def test_info_shape() -> None:
    info = ModelRouter(MOCK_CFG).info()
    assert info["is_mock"] is True
    assert info["profile"] == "mock"
    assert set(info["tiers"].keys()) == {"main", "cheap"}


def test_live_missing_base_url_raises_actionable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TEST_BASE_URL_XYZ", raising=False)
    router = ModelRouter(LIVE_CFG)
    assert router.is_mock is False
    with pytest.raises(ProviderError) as exc:
        router.complete(agent="writer", system="s", messages=[])
    text = str(exc.value)
    assert "TEST_BASE_URL_XYZ" in text
    assert "--mock" in text


def test_live_missing_key_raises_without_leak(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_BASE_URL_XYZ", "http://localhost:9/v1")
    monkeypatch.delenv("TEST_API_KEY_XYZ", raising=False)
    router = ModelRouter(LIVE_CFG)
    with pytest.raises(ProviderError) as exc:
        router.complete(agent="writer", system="s", messages=[])
    text = str(exc.value)
    assert "TEST_API_KEY_XYZ" in text
    assert "Bearer" not in text
    assert "SECRET" not in text


def test_unknown_tier_raises() -> None:
    router = ModelRouter(LIVE_CFG)
    with pytest.raises(ProviderError, match="tiers"):
        router.complete(agent="x", system="s", messages=[], tier="nope")
