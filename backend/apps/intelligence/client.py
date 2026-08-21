"""
Single shared LLM orchestration client — every other app (datapipeline,
rules_engine, analytics, assistant) calls through this module, never an LLM
API directly. See docs/architecture/intelligence.md for the full design
rationale; summary:

  - Claude (Sonnet) is the one-time REFERENCE author of the golden pipeline
    and rule set, used for the demo's reference organization. In this build
    that authoring happened as hand-reviewed code (this repo's golden
    pipeline/rule-set files), not a live API call — ANTHROPIC_API_KEY is
    wired up here for completeness/future use but is not required at runtime.
  - DeepSeek is the DEFAULT runtime provider for dynamic, per-organization
    pipeline/rule authoring — this is what actually runs for a new customer.
  - OpenRouter is a drop-in alternate runtime provider selected via
    LLM_RUNTIME_PROVIDER=openrouter; same OpenAI-compatible client code path.
  - Both DeepSeek and OpenRouter are reached through a local SOCKS5 proxy
    (socks5h — DNS resolves through the proxy too, avoiding leaks).
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from decimal import Decimal

import httpx
from django.conf import settings

logger = logging.getLogger("apps.intelligence")

# Approximate USD per 1M tokens (prompt, completion). Rough public list prices
# as of this build — good enough for the demo's cost narrative, not a billing
# system. Update as providers change pricing.
_PRICING_PER_1M = {
    ("deepseek", "deepseek-chat"): (Decimal("0.27"), Decimal("1.10")),
    ("openrouter", "deepseek/deepseek-chat"): (Decimal("0.30"), Decimal("1.20")),
    ("anthropic", "claude-sonnet-4-5"): (Decimal("3.00"), Decimal("15.00")),
}


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: int = 0
    raw: dict = field(default_factory=dict)
    tool_calls: list = field(default_factory=list)


class LLMProxyUnavailable(RuntimeError):
    pass


def _proxy_mounts() -> dict | None:
    if not settings.LLM_PROXY_ENABLED or not settings.LLM_SOCKS_PROXY_URL:
        return None
    try:
        from httpx_socks import SyncProxyTransport
    except ImportError:
        logger.error("httpx-socks not installed but LLM_PROXY_ENABLED=1 — cannot reach DeepSeek/OpenRouter.")
        return None
    # python-socks (which httpx-socks wraps) only recognizes the bare
    # "socks5" scheme — it has no separate "socks5h" scheme string, but its
    # SOCKS5 client always sends the destination HOSTNAME to the proxy for
    # remote resolution (that's what distinguishes SOCKS5 from SOCKS4 in the
    # protocol itself), which is exactly the "resolve DNS through the proxy,
    # not locally" behavior socks5h denotes elsewhere (e.g. curl/requests).
    # So we accept LLM_SOCKS_PROXY_URL written as socks5h:// (matching the
    # operator's proxy config / the master spec's convention) and normalize
    # it here rather than silently failing on an "invalid scheme" error.
    proxy_url = settings.LLM_SOCKS_PROXY_URL.replace("socks5h://", "socks5://", 1)
    transport = SyncProxyTransport.from_url(proxy_url)
    return {"all://": transport}


def startup_proxy_self_test() -> bool:
    """
    Fails loudly in logs (not silently) if the local SOCKS proxy the operator
    is expected to be running is unreachable. Called once from
    IntelligenceConfig.ready() for real server processes.
    """
    if not settings.LLM_PROXY_ENABLED:
        logger.warning("[intelligence] LLM_PROXY_ENABLED=0 — DeepSeek/OpenRouter calls will go direct, no proxy.")
        return True
    mounts = _proxy_mounts()
    if mounts is None:
        logger.error("[intelligence] LLM proxy is enabled but could not be configured — check LLM_SOCKS_PROXY_URL.")
        return False
    provider = settings.LLM_RUNTIME_PROVIDER
    base_url = settings.DEEPSEEK_BASE_URL if provider == "deepseek" else settings.OPENROUTER_BASE_URL
    try:
        with httpx.Client(mounts=mounts, timeout=8.0) as client:
            resp = client.get(base_url)
            logger.info(
                "[intelligence] LLM proxy self-test OK: reached %s through %s (status %s).",
                base_url, settings.LLM_SOCKS_PROXY_URL, resp.status_code,
            )
            return True
    except Exception as exc:
        logger.error(
            "[intelligence] LLM proxy self-test FAILED: could not reach %s through %s (%s). "
            "DeepSeek/OpenRouter-backed pipeline/rule authoring will not work until this is fixed.",
            base_url, settings.LLM_SOCKS_PROXY_URL, exc,
        )
        return False


def _runtime_provider_config(provider: str | None = None):
    provider = provider or settings.LLM_RUNTIME_PROVIDER
    if provider == "openrouter":
        return provider, settings.OPENROUTER_BASE_URL, settings.OPENROUTER_API_KEY, settings.OPENROUTER_MODEL
    return "deepseek", settings.DEEPSEEK_BASE_URL, settings.DEEPSEEK_API_KEY, settings.DEEPSEEK_MODEL


def _estimate_cost(provider: str, model: str, prompt_tokens: int, completion_tokens: int) -> Decimal:
    prices = _PRICING_PER_1M.get((provider, model))
    if not prices:
        return Decimal("0")
    prompt_price, completion_price = prices
    return (Decimal(prompt_tokens) / Decimal(1_000_000) * prompt_price) + (
        Decimal(completion_tokens) / Decimal(1_000_000) * completion_price
    )


def runtime_chat_completion(
    messages: list[dict],
    *,
    provider: str | None = None,
    max_tokens: int = 4096,
    temperature: float = 0.2,
    response_format_json: bool = False,
    tools: list[dict] | None = None,
) -> LLMResult:
    """
    Calls the configured runtime provider's OpenAI-compatible /chat/completions
    endpoint through the SOCKS proxy. Used for dynamic, per-organization
    pipeline/rule authoring+repair, decision explanations, dashboard analysis,
    and the assistant — i.e. every runtime LLM call except the one-time
    Claude-authored golden reference implementation.
    """
    provider, base_url, api_key, model = _runtime_provider_config(provider)
    if not api_key:
        raise LLMProxyUnavailable(
            f"No API key configured for provider '{provider}'. Set {provider.upper()}_API_KEY in .env."
        )

    payload = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature}
    if response_format_json:
        payload["response_format"] = {"type": "json_object"}
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    mounts = _proxy_mounts()

    start = time.monotonic()
    with httpx.Client(mounts=mounts, timeout=90.0) as client:
        resp = client.post(f"{base_url.rstrip('/')}/chat/completions", json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
    latency_ms = int((time.monotonic() - start) * 1000)

    message = data["choices"][0]["message"]
    usage = data.get("usage", {})
    return LLMResult(
        text=message.get("content") or "",
        provider=provider,
        model=model,
        prompt_tokens=usage.get("prompt_tokens", 0),
        completion_tokens=usage.get("completion_tokens", 0),
        total_tokens=usage.get("total_tokens", 0),
        latency_ms=latency_ms,
        raw=data,
        tool_calls=message.get("tool_calls") or [],
    )


def log_llm_call(
    *, organization, purpose: str, result: LLMResult | None, success: bool,
    error_detail: str = "", related_object_type: str = "", related_object_id: str = "",
):
    from apps.intelligence.models import LLMCallLog

    if result is not None:
        cost = _estimate_cost(result.provider, result.model, result.prompt_tokens, result.completion_tokens)
        LLMCallLog.objects.create(
            organization=organization,
            provider=result.provider,
            model=result.model,
            purpose=purpose,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_tokens=result.total_tokens,
            estimated_cost_usd=cost,
            latency_ms=result.latency_ms,
            success=success,
            error_detail=error_detail,
            related_object_type=related_object_type,
            related_object_id=str(related_object_id) if related_object_id else "",
        )
    else:
        LLMCallLog.objects.create(
            organization=organization,
            provider=settings.LLM_RUNTIME_PROVIDER,
            model="",
            purpose=purpose,
            success=False,
            error_detail=error_detail,
            related_object_type=related_object_type,
            related_object_id=str(related_object_id) if related_object_id else "",
        )


def complete_and_log(
    messages: list[dict], *, organization, purpose: str, related_object_type: str = "",
    related_object_id: str = "", **kwargs,
) -> LLMResult:
    """Convenience wrapper: run a runtime completion and log it in one call."""
    try:
        result = runtime_chat_completion(messages, **kwargs)
    except Exception as exc:
        logger.exception("[intelligence] LLM call failed (purpose=%s)", purpose)
        log_llm_call(
            organization=organization, purpose=purpose, result=None, success=False,
            error_detail=str(exc), related_object_type=related_object_type, related_object_id=related_object_id,
        )
        raise
    log_llm_call(
        organization=organization, purpose=purpose, result=result, success=True,
        related_object_type=related_object_type, related_object_id=related_object_id,
    )
    return result
