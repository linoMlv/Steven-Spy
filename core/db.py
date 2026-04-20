"""Couche persistance — SQLAlchemy Core, agnostique SQLite/Postgres.

L'API publique (mêmes noms de fonctions, mêmes signatures) est préservée :
les anciens callers continuent d'accéder aux résultats via `row["col"]`.

Le schéma est piloté par Alembic (`alembic upgrade head`). `init_db()` est
conservée comme bootstrap idempotent — elle applique les migrations en
attente.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterator

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    delete,
    func,
    insert,
    select,
    text,
    update,
)
from sqlalchemy.engine import Engine, Row, RowMapping

from config.settings import PROJECT_ROOT, get_settings

metadata = MetaData()

sources = Table(
    "sources",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String, nullable=False),
    Column("url", String),
    Column("script_path", String, nullable=False, unique=True),
    Column("cron_expr", String, nullable=False),
    Column("criteria", String),
    Column("active", Integer, nullable=False, server_default="1"),
    Column("created_at", String, nullable=False),
)

events = Table(
    "events",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("source_id", Integer, ForeignKey("sources.id"), nullable=False),
    Column("title", String),
    Column("url", String),
    Column("content_hash", String),
    Column("score", Integer),
    Column("summary", Text),
    Column("alerted", Integer, nullable=False, server_default="0"),
    Column("created_at", String, nullable=False),
    Index("idx_events_source", "source_id"),
    Index("idx_events_alerted", "alerted", "created_at"),
)

pending_alerts = Table(
    "pending_alerts",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("event_json", Text, nullable=False),
    Column("created_at", String, nullable=False),
    Column("sent_at", String),
    Index("idx_pending_unsent", "sent_at", "id"),
)

memories = Table(
    "memories",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("content", Text, nullable=False),
    Column("created_at", String, nullable=False),
)

llm_usage = Table(
    "llm_usage",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("created_at", String, nullable=False),
    Column("context", String, nullable=False),  # 'orchestrator' | 'scorer' | 'recap' | ...
    Column("model", String, nullable=False),
    Column("tokens_in", Integer, nullable=False, server_default="0"),
    Column("tokens_out", Integer, nullable=False, server_default="0"),
    Column("cost_usd", Float, nullable=False, server_default="0"),
    Column("latency_ms", Integer),
    Index("idx_usage_created", "created_at"),
    Index("idx_usage_context", "context", "created_at"),
)


# ─────────────────────────────────────────────────────────────────────────────
# Engine / connexion
# ─────────────────────────────────────────────────────────────────────────────

@lru_cache(maxsize=1)
def engine() -> Engine:
    url = get_settings().database.url
    # SQLite : résoudre le chemin relatif au PROJECT_ROOT et créer le dossier.
    if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
        rel = url[len("sqlite:///"):]
        abs_path = PROJECT_ROOT / rel
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{abs_path}"
    eng = create_engine(url, future=True, pool_pre_ping=True)
    if url.startswith("sqlite"):
        with eng.begin() as conn:
            conn.exec_driver_sql("PRAGMA foreign_keys = ON")
    return eng


def reset_engine_cache() -> None:
    """Force la prochaine résolution d'engine — utilisé par les tests."""
    engine.cache_clear()


@contextmanager
def connect() -> Iterator[Any]:
    with engine().begin() as conn:
        yield conn


# ─────────────────────────────────────────────────────────────────────────────
# Bootstrap / migrations
# ─────────────────────────────────────────────────────────────────────────────

def init_db() -> None:
    """Applique les migrations Alembic en attente. Idempotent.

    Si Alembic n'est pas configuré (env minimal de test), retombe sur un
    `metadata.create_all` direct pour ne pas bloquer.
    """
    eng = engine()
    try:
        from alembic import command  # type: ignore
        from alembic.config import Config  # type: ignore

        alembic_ini = PROJECT_ROOT / "alembic.ini"
        if alembic_ini.exists():
            cfg = Config(str(alembic_ini))
            cfg.set_main_option("sqlalchemy.url", str(eng.url))
            command.upgrade(cfg, "head")
            return
    except ImportError:
        pass
    # Fallback : créer toutes les tables d'après la metadata SQLAlchemy.
    metadata.create_all(eng)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ─────────────────────────────────────────────────────────────────────────────
# Sources
# ─────────────────────────────────────────────────────────────────────────────

def add_source(
    name: str, url: str, script_path: str, cron_expr: str, criteria: str = ""
) -> int:
    with connect() as conn:
        result = conn.execute(
            insert(sources).values(
                name=name,
                url=url,
                script_path=script_path,
                cron_expr=cron_expr,
                criteria=criteria,
                active=1,
                created_at=now_iso(),
            )
        )
        return int(result.inserted_primary_key[0])


def get_source(source_id: int) -> RowMapping | None:
    with connect() as conn:
        row = conn.execute(select(sources).where(sources.c.id == source_id)).mappings().first()
        return row


def list_sources(active_only: bool = True) -> list[RowMapping]:
    stmt = select(sources)
    if active_only:
        stmt = stmt.where(sources.c.active == 1)
    with connect() as conn:
        return list(conn.execute(stmt).mappings().all())


def delete_source(source_id: int) -> bool:
    with connect() as conn:
        result = conn.execute(delete(sources).where(sources.c.id == source_id))
        return result.rowcount > 0


def update_source_active(source_id: int, active: bool) -> bool:
    with connect() as conn:
        result = conn.execute(
            update(sources).where(sources.c.id == source_id).values(active=1 if active else 0)
        )
        return result.rowcount > 0


# ─────────────────────────────────────────────────────────────────────────────
# Events
# ─────────────────────────────────────────────────────────────────────────────

def record_event(
    source_id: int,
    title: str,
    url: str,
    content_hash: str,
    score: int,
    summary: str,
    alerted: bool,
) -> int:
    with connect() as conn:
        result = conn.execute(
            insert(events).values(
                source_id=source_id,
                title=title,
                url=url,
                content_hash=content_hash,
                score=score,
                summary=summary,
                alerted=1 if alerted else 0,
                created_at=now_iso(),
            )
        )
        return int(result.inserted_primary_key[0])


def list_events(
    source_id: int | None = None,
    min_score: int | None = None,
    since_iso: str | None = None,
    limit: int = 50,
) -> list[RowMapping]:
    stmt = select(events)
    if source_id is not None:
        stmt = stmt.where(events.c.source_id == source_id)
    if min_score is not None:
        stmt = stmt.where(events.c.score >= min_score)
    if since_iso is not None:
        stmt = stmt.where(events.c.created_at >= since_iso)
    stmt = stmt.order_by(events.c.created_at.desc()).limit(int(limit))
    with connect() as conn:
        return list(conn.execute(stmt).mappings().all())


def pending_recap_events(since_iso: str) -> list[RowMapping]:
    stmt = (
        select(events)
        .where(events.c.alerted == 0, events.c.created_at >= since_iso)
        .order_by(events.c.score.desc())
    )
    with connect() as conn:
        return list(conn.execute(stmt).mappings().all())


# ─────────────────────────────────────────────────────────────────────────────
# Pending alerts (file producteur/consommateur)
# ─────────────────────────────────────────────────────────────────────────────

def enqueue_alert(event_json: str) -> int:
    with connect() as conn:
        result = conn.execute(
            insert(pending_alerts).values(event_json=event_json, created_at=now_iso())
        )
        return int(result.inserted_primary_key[0])


def fetch_pending_alerts(limit: int = 50) -> list[RowMapping]:
    stmt = (
        select(pending_alerts)
        .where(pending_alerts.c.sent_at.is_(None))
        .order_by(pending_alerts.c.id.asc())
        .limit(limit)
    )
    with connect() as conn:
        return list(conn.execute(stmt).mappings().all())


def mark_alert_sent(alert_id: int) -> None:
    with connect() as conn:
        conn.execute(
            update(pending_alerts)
            .where(pending_alerts.c.id == alert_id)
            .values(sent_at=now_iso())
        )


# ─────────────────────────────────────────────────────────────────────────────
# Mémoire persistante
# ─────────────────────────────────────────────────────────────────────────────

def add_memory(content: str) -> int:
    with connect() as conn:
        result = conn.execute(
            insert(memories).values(content=content, created_at=now_iso())
        )
        return int(result.inserted_primary_key[0])


def delete_memory(memory_id: int) -> bool:
    with connect() as conn:
        result = conn.execute(delete(memories).where(memories.c.id == memory_id))
        return result.rowcount > 0


def list_memories() -> list[RowMapping]:
    with connect() as conn:
        return list(
            conn.execute(select(memories).order_by(memories.c.id.asc())).mappings().all()
        )


# ─────────────────────────────────────────────────────────────────────────────
# Cost / token usage tracking
# ─────────────────────────────────────────────────────────────────────────────

def record_llm_usage(
    context: str,
    model: str,
    tokens_in: int,
    tokens_out: int,
    cost_usd: float,
    latency_ms: int | None = None,
) -> None:
    with connect() as conn:
        conn.execute(
            insert(llm_usage).values(
                created_at=now_iso(),
                context=context,
                model=model,
                tokens_in=int(tokens_in),
                tokens_out=int(tokens_out),
                cost_usd=float(cost_usd),
                latency_ms=int(latency_ms) if latency_ms is not None else None,
            )
        )


def llm_usage_summary(since_iso: str | None = None) -> dict:
    stmt = select(
        func.count().label("calls"),
        func.coalesce(func.sum(llm_usage.c.tokens_in), 0).label("tokens_in"),
        func.coalesce(func.sum(llm_usage.c.tokens_out), 0).label("tokens_out"),
        func.coalesce(func.sum(llm_usage.c.cost_usd), 0.0).label("cost_usd"),
    )
    if since_iso is not None:
        stmt = stmt.where(llm_usage.c.created_at >= since_iso)
    with connect() as conn:
        row = conn.execute(stmt).mappings().first()
    return {
        "calls": int(row["calls"]) if row else 0,
        "tokens_in": int(row["tokens_in"]) if row else 0,
        "tokens_out": int(row["tokens_out"]) if row else 0,
        "cost_usd": float(row["cost_usd"]) if row else 0.0,
    }
