import pytest


def test_query_sources_returns_active_only_by_default(fresh_db):
    from tools import query_sources_tool

    sid = fresh_db.add_source("alpha", "http://a", "scripts/a.py", "0 * * * *", "kw alpha")
    fresh_db.add_source("beta", "http://b", "scripts/b.py", "0 * * * *", "")
    fresh_db.update_source_active(sid, False)

    res = query_sources_tool.run()
    names = {s["name"] for s in res["sources"]}
    assert names == {"beta"}

    res_all = query_sources_tool.run(include_inactive=True)
    assert res_all["count"] == 2


def test_query_events_filters(fresh_db):
    from tools import query_events_tool

    sid = fresh_db.add_source("s", "http://x", "scripts/s.py", "0 * * * *", "")
    fresh_db.record_event(sid, "low", "u1", "h1", 3, "sum", False)
    fresh_db.record_event(sid, "mid", "u2", "h2", 6, "sum", False)
    fresh_db.record_event(sid, "high", "u3", "h3", 9, "sum", True)

    res = query_events_tool.run(min_score=7)
    assert res["count"] == 1
    assert res["events"][0]["title"] == "high"

    res = query_events_tool.run(source_id=sid, limit=200)
    assert res["count"] == 3


def test_query_events_rejects_invalid_score(fresh_db):
    from tools import query_events_tool
    from tools._common import ToolError

    with pytest.raises(ToolError):
        query_events_tool.run(min_score=42)
    with pytest.raises(ToolError):
        query_events_tool.run(since_hours=0)


def test_unpromote_marks_inactive_and_removes_file(fresh_db, monkeypatch, tmp_path):
    from config.settings import PROJECT_ROOT
    from tools import unpromote_script_tool

    script = PROJECT_ROOT / "scripts" / "_test_unpromote.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("# fake\n")

    sid = fresh_db.add_source(
        "tmp", "http://x", str(script.relative_to(PROJECT_ROOT)), "0 * * * *", ""
    )

    # Mock crontab pour ne pas toucher au cron de l'utilisateur.
    from tools import unpromote_script_tool as ust

    monkeypatch.setattr(ust, "remove_source_cron", lambda _id: 1)

    res = unpromote_script_tool.run(sid)
    assert res["marked_inactive"] is True
    assert res["file_removed"] is True
    assert not script.exists()

    row = fresh_db.get_source(sid)
    assert row["active"] == 0


def test_alembic_version_stamped_on_init(fresh_db):
    from sqlalchemy import text

    with fresh_db.connect() as conn:
        v = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert v == "0001_baseline"
