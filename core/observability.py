"""Observabilité centralisée : logs structurés, métriques Prometheus, tracing OTel.

Usage :
    from core.observability import setup_observability, get_logger, metrics, tracer

    setup_observability()           # à appeler une fois au démarrage
    log = get_logger(__name__)
    log.info("event", source_id=42)
    metrics.alerts_sent.inc()
    with tracer.start_as_current_span("llm.completion"):
        ...
"""
from __future__ import annotations

import logging
import sys
from dataclasses import dataclass

import structlog
from prometheus_client import Counter, Gauge, Histogram, start_http_server

from config.settings import get_settings


# ─────────────────────────────────────────────────────────────────────────────
# Logging structuré
# ─────────────────────────────────────────────────────────────────────────────

_LOGGING_CONFIGURED = False


def setup_logging() -> None:
    global _LOGGING_CONFIGURED
    if _LOGGING_CONFIGURED:
        return
    obs = get_settings().observability

    level = getattr(logging, obs.log_level.upper(), logging.INFO)
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stderr,
        level=level,
    )

    processors: list = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]
    if obs.log_format == "json":
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer(colors=True))

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
    _LOGGING_CONFIGURED = True


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)


# ─────────────────────────────────────────────────────────────────────────────
# Métriques Prometheus
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class Metrics:
    # Orchestrateur
    user_messages: Counter
    orchestrator_iterations: Histogram
    orchestrator_duration: Histogram
    tool_calls: Counter
    tool_errors: Counter
    # Runner / pipeline cron
    runner_items_processed: Counter
    runner_duplicates: Counter
    runner_alerts: Counter
    runner_script_failures: Counter
    # Alertes (producteur / consommateur)
    alerts_enqueued: Counter
    alerts_sent: Counter
    alerts_send_failures: Counter
    pending_alerts_backlog: Gauge
    # LLM
    llm_calls: Counter
    llm_tokens: Counter
    llm_cost_usd: Counter
    llm_latency: Histogram
    # Sources
    active_sources: Gauge


def _build_metrics() -> Metrics:
    return Metrics(
        user_messages=Counter(
            "steven_user_messages_total",
            "Messages utilisateur reçus par l'orchestrateur.",
            ["channel"],
        ),
        orchestrator_iterations=Histogram(
            "steven_orchestrator_iterations",
            "Itérations LLM↔tool par message utilisateur.",
            buckets=(1, 2, 3, 5, 8, 12, 15, 20),
        ),
        orchestrator_duration=Histogram(
            "steven_orchestrator_duration_seconds",
            "Durée totale d'un tour utilisateur.",
            buckets=(0.5, 1, 2, 5, 10, 30, 60, 120, 300),
        ),
        tool_calls=Counter(
            "steven_tool_calls_total", "Appels de tools par nom.", ["tool"]
        ),
        tool_errors=Counter(
            "steven_tool_errors_total", "Erreurs renvoyées par les tools.", ["tool"]
        ),
        runner_items_processed=Counter(
            "steven_runner_items_total",
            "Items traités par le runner cron.",
            ["source_id"],
        ),
        runner_duplicates=Counter(
            "steven_runner_duplicates_total",
            "Items filtrés comme doublons.",
            ["source_id"],
        ),
        runner_alerts=Counter(
            "steven_runner_alerts_total",
            "Items ayant déclenché une alerte.",
            ["source_id"],
        ),
        runner_script_failures=Counter(
            "steven_runner_script_failures_total",
            "Exécutions de scripts en erreur.",
            ["source_id", "kind"],
        ),
        alerts_enqueued=Counter(
            "steven_alerts_enqueued_total", "Alertes écrites dans pending_alerts."
        ),
        alerts_sent=Counter(
            "steven_alerts_sent_total", "Alertes envoyées avec succès au notifier."
        ),
        alerts_send_failures=Counter(
            "steven_alerts_send_failures_total", "Échecs d'envoi vers le notifier."
        ),
        pending_alerts_backlog=Gauge(
            "steven_pending_alerts_backlog",
            "Taille courante de la file pending_alerts (non envoyées).",
        ),
        llm_calls=Counter(
            "steven_llm_calls_total",
            "Appels LLM.",
            ["context", "model", "status"],
        ),
        llm_tokens=Counter(
            "steven_llm_tokens_total", "Tokens consommés.", ["context", "model", "direction"]
        ),
        llm_cost_usd=Counter(
            "steven_llm_cost_usd_total", "Coût cumulé en USD.", ["context", "model"]
        ),
        llm_latency=Histogram(
            "steven_llm_latency_seconds",
            "Latence des appels LLM.",
            ["context"],
            buckets=(0.2, 0.5, 1, 2, 4, 8, 16, 32, 64),
        ),
        active_sources=Gauge(
            "steven_active_sources", "Nombre de sources actives en DB."
        ),
    )


metrics: Metrics = _build_metrics()

_PROM_SERVER_STARTED = False


def start_metrics_server() -> None:
    """Lance le HTTP server Prometheus si port > 0 et pas déjà démarré.

    Tolérant aux collisions : un processus cron (runner, recap) qui démarre
    alors que le bot principal a déjà bindé le port se contente d'un warning
    au lieu de crasher.
    """
    global _PROM_SERVER_STARTED
    if _PROM_SERVER_STARTED:
        return
    port = get_settings().observability.prometheus_port
    if not (port and port > 0):
        return
    try:
        start_http_server(port)
        _PROM_SERVER_STARTED = True
        get_logger(__name__).info("prometheus_started", port=port)
    except OSError as exc:
        get_logger(__name__).warning(
            "prometheus_port_busy", port=port, error=str(exc)
        )


# ─────────────────────────────────────────────────────────────────────────────
# Tracing OpenTelemetry
# ─────────────────────────────────────────────────────────────────────────────

_TRACER = None


def _init_tracer():
    global _TRACER
    if _TRACER is not None:
        return _TRACER
    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider

    obs = get_settings().observability
    provider = TracerProvider(resource=Resource.create({"service.name": obs.otel_service_name}))

    if obs.otel_endpoint:
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        exporter = OTLPSpanExporter(endpoint=obs.otel_endpoint, insecure=True)
        provider.add_span_processor(BatchSpanProcessor(exporter))

    trace.set_tracer_provider(provider)
    _TRACER = trace.get_tracer(obs.otel_service_name)
    return _TRACER


class _LazyTracer:
    """Proxy : initialise le tracer à la première utilisation.

    Permet d'importer `tracer` partout sans forcer le coût d'init OTel
    avant `setup_observability`.
    """

    def __getattr__(self, item):
        return getattr(_init_tracer(), item)


tracer = _LazyTracer()


# ─────────────────────────────────────────────────────────────────────────────
# Bootstrap global
# ─────────────────────────────────────────────────────────────────────────────

def setup_observability() -> None:
    setup_logging()
    _init_tracer()
    start_metrics_server()
