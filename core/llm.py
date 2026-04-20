"""Abstraction fine au-dessus de LiteLLM.

- `llm_kwargs()` : centralise model/temperature/max_tokens/api_key/base_url.
- `complete()` : wrapper observable autour de `litellm.completion` — enregistre
  coût, tokens, latence en DB, incrémente les compteurs Prometheus, ouvre un
  span OpenTelemetry.

Appeler `complete(messages, context="...", **overrides)` au lieu de
`litellm.completion(...)` pour bénéficier de l'instrumentation.
"""
from __future__ import annotations

import time
from typing import Any

import litellm

from config.settings import get_settings
from core import db
from core.observability import get_logger, metrics, tracer

# Retry intégré sur erreurs transitoires (5xx, timeouts, rate-limits).
litellm.num_retries = 3

log = get_logger(__name__)


def llm_kwargs(messages: list[dict], **overrides: Any) -> dict:
    """Construit les kwargs `litellm.completion` à partir des settings."""
    s = get_settings().llm
    kw: dict[str, Any] = {
        "model": s.model,
        "messages": messages,
        "temperature": s.temperature,
        "max_tokens": s.max_tokens,
    }
    if s.api_key:
        kw["api_key"] = s.api_key
    if s.base_url:
        kw["api_base"] = s.base_url
    kw.update(overrides)
    return kw


def _extract_usage(resp: Any) -> tuple[int, int]:
    try:
        usage = resp.get("usage") or {}
        return int(usage.get("prompt_tokens", 0) or 0), int(
            usage.get("completion_tokens", 0) or 0
        )
    except Exception:
        return 0, 0


def _extract_cost(resp: Any) -> float:
    try:
        return float(litellm.completion_cost(completion_response=resp) or 0.0)
    except Exception:
        return 0.0


def complete(messages: list[dict], *, context: str, **overrides: Any) -> Any:
    """Appelle le LLM et enregistre l'usage.

    `context` identifie l'appelant ('orchestrator', 'scorer', 'recap', …) et
    sert de label de métrique + colonne DB pour les requêtes de coût.
    """
    kwargs = llm_kwargs(messages, **overrides)
    model = kwargs.get("model", "unknown")

    start = time.perf_counter()
    with tracer.start_as_current_span(
        f"llm.complete.{context}",
        attributes={"llm.model": model, "llm.context": context},
    ) as span:
        try:
            resp = litellm.completion(**kwargs)
        except Exception as exc:
            latency = time.perf_counter() - start
            metrics.llm_calls.labels(context=context, model=model, status="error").inc()
            metrics.llm_latency.labels(context=context).observe(latency)
            log.error(
                "llm_error",
                context=context,
                model=model,
                error=str(exc),
                latency_ms=int(latency * 1000),
            )
            span.record_exception(exc)
            span.set_status_description(str(exc))
            raise

    latency = time.perf_counter() - start
    tokens_in, tokens_out = _extract_usage(resp)
    cost = _extract_cost(resp)

    metrics.llm_calls.labels(context=context, model=model, status="ok").inc()
    metrics.llm_latency.labels(context=context).observe(latency)
    if tokens_in:
        metrics.llm_tokens.labels(context=context, model=model, direction="in").inc(tokens_in)
    if tokens_out:
        metrics.llm_tokens.labels(context=context, model=model, direction="out").inc(tokens_out)
    if cost:
        metrics.llm_cost_usd.labels(context=context, model=model).inc(cost)

    try:
        db.record_llm_usage(
            context=context,
            model=model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=cost,
            latency_ms=int(latency * 1000),
        )
    except Exception:
        log.exception("llm_usage_record_failed", context=context)

    log.debug(
        "llm_ok",
        context=context,
        model=model,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        cost_usd=cost,
        latency_ms=int(latency * 1000),
    )
    return resp
