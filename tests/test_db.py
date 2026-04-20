def test_add_and_get_source(fresh_db):
    sid = fresh_db.add_source("hn", "https://hnrss.org", "scripts/hn.py", "*/30 * * * *")
    src = fresh_db.get_source(sid)
    assert src["name"] == "hn"
    assert src["active"] == 1


def test_record_and_recap_events(fresh_db):
    sid = fresh_db.add_source("s", "http://x", "scripts/x.py", "* * * * *")
    fresh_db.record_event(sid, "t1", "u1", "h1", 5, "sum", alerted=False)
    fresh_db.record_event(sid, "t2", "u2", "h2", 9, "sum2", alerted=True)
    pending = fresh_db.pending_recap_events("1970-01-01T00:00:00+00:00")
    assert len(pending) == 1
    assert pending[0]["title"] == "t1"
