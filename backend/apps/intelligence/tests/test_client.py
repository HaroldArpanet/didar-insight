"""
Mocked tests for the shared LLM client (apps.intelligence.client) — no real
network calls. A small number of real calls against the live DeepSeek API
(through the SOCKS proxy) are exercised separately by
apps.rules_engine.engine.run_golden_rule_set against the reference
organization, confirming live integration actually works end to end.
"""
from unittest.mock import MagicMock, patch

import pytest
from django.test import override_settings

from apps.intelligence.client import LLMProxyUnavailable, _proxy_mounts, runtime_chat_completion


def test_missing_api_key_raises_before_any_network_call():
    with override_settings(DEEPSEEK_API_KEY="", LLM_RUNTIME_PROVIDER="deepseek"):
        with pytest.raises(LLMProxyUnavailable):
            runtime_chat_completion([{"role": "user", "content": "hi"}])


def test_socks5h_scheme_is_normalized_for_python_socks():
    with override_settings(LLM_PROXY_ENABLED=True, LLM_SOCKS_PROXY_URL="socks5h://127.0.0.1:10809"):
        mounts = _proxy_mounts()
        assert mounts is not None
        assert "all://" in mounts


@patch("apps.intelligence.client.httpx.Client")
def test_runtime_chat_completion_parses_usage_and_text(mock_client_cls):
    mock_response = MagicMock()
    mock_response.raise_for_status.return_value = None
    mock_response.json.return_value = {
        "choices": [{"message": {"content": "پاسخ آزمایشی", "tool_calls": []}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }
    mock_client = MagicMock()
    mock_client.post.return_value = mock_response
    mock_client_cls.return_value.__enter__.return_value = mock_client

    with override_settings(DEEPSEEK_API_KEY="test-key", LLM_RUNTIME_PROVIDER="deepseek", LLM_PROXY_ENABLED=False):
        result = runtime_chat_completion([{"role": "user", "content": "سلام"}])

    assert result.text == "پاسخ آزمایشی"
    assert result.prompt_tokens == 10
    assert result.total_tokens == 15
    assert result.provider == "deepseek"


@patch("apps.intelligence.client.httpx.Client")
def test_tool_calls_are_surfaced_on_the_result(mock_client_cls):
    mock_response = MagicMock()
    mock_response.raise_for_status.return_value = None
    mock_response.json.return_value = {
        "choices": [{"message": {"content": "", "tool_calls": [{"id": "1", "function": {"name": "search_customers", "arguments": "{}"}}]}}],
        "usage": {},
    }
    mock_client = MagicMock()
    mock_client.post.return_value = mock_response
    mock_client_cls.return_value.__enter__.return_value = mock_client

    with override_settings(DEEPSEEK_API_KEY="test-key", LLM_PROXY_ENABLED=False):
        result = runtime_chat_completion([{"role": "user", "content": "چند مشتری؟"}], tools=[{"type": "function"}])

    assert len(result.tool_calls) == 1
    assert result.tool_calls[0]["function"]["name"] == "search_customers"
