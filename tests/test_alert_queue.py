import json


def test_dispatch_alert_enqueues_row(fresh_db):
    from notifiers import alerts

    alerts.dispatch_alert(
        {"title": "Artémis III", "summary": "Nouvelle date", "url": "https://x", "score": 9}
    )
    pending = fresh_db.fetch_pending_alerts()
    assert len(pending) == 1
    payload = json.loads(pending[0]["event_json"])
    assert payload["title"] == "Artémis III"
    assert pending[0]["sent_at"] is None


def test_mark_alert_sent_removes_from_pending(fresh_db):
    from notifiers import alerts

    alerts.dispatch_alert({"title": "t", "summary": "", "url": "", "score": 5})
    [row] = fresh_db.fetch_pending_alerts()
    fresh_db.mark_alert_sent(row["id"])
    assert fresh_db.fetch_pending_alerts() == []


def test_dispatch_message_uses_raw_flag(fresh_db):
    from notifiers import alerts

    alerts.dispatch_message("📰 Récap hebdomadaire ici")
    [row] = fresh_db.fetch_pending_alerts()
    payload = json.loads(row["event_json"])
    assert payload["_raw"] is True
    assert payload["message"].startswith("📰")


def test_dispatch_alert_non_serializable_skipped(fresh_db):
    from notifiers import alerts

    alerts.dispatch_alert({"oops": object()})
    assert fresh_db.fetch_pending_alerts() == []


def test_format_alert_contains_expected_fields():
    from notifiers.base import format_alert

    out = format_alert(
        {"title": "T", "summary": "S", "url": "http://u", "score": 8, "reason": "R"}
    )
    assert "🚨" in out and "8/10" in out and "T" in out
    assert "S" in out and "R" in out and "http://u" in out
