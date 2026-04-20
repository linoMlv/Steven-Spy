import pytest


def test_remember_stores_and_returns_id(fresh_db):
    from tools import remember_tool

    res = remember_tool.run("Pour les blogs, cron par défaut = '0 * * * *'")
    assert res["id"] >= 1
    [row] = fresh_db.list_memories()
    assert row["content"].startswith("Pour les blogs")


def test_remember_rejects_empty(fresh_db):
    from tools import remember_tool
    from tools._common import ToolError

    with pytest.raises(ToolError):
        remember_tool.run("")
    with pytest.raises(ToolError):
        remember_tool.run("   ")


def test_remember_rejects_oversized(fresh_db):
    from tools import remember_tool
    from tools._common import ToolError

    with pytest.raises(ToolError):
        remember_tool.run("x" * 2001)


def test_forget_removes_existing(fresh_db):
    from tools import forget_tool, remember_tool

    res = remember_tool.run("clé API NASA = abc123")
    forget_tool.run(res["id"])
    assert fresh_db.list_memories() == []


def test_forget_unknown_id_raises(fresh_db):
    from tools import forget_tool
    from tools._common import ToolError

    with pytest.raises(ToolError):
        forget_tool.run(9999)


def test_orchestrator_injects_memories_in_system(fresh_db, monkeypatch):
    from agent import orchestrator as orch_mod

    fresh_db.add_memory("Toujours utiliser cron */30 pour les flux RSS")
    fresh_db.add_memory("Clé API GitHub : ghp_FAKE")

    captured = {}

    def fake_completion(messages, **kw):
        captured["messages"] = messages
        return {
            "choices": [
                {"message": {"content": "Désolé, je suis dédié à la veille.", "tool_calls": None}}
            ]
        }

    monkeypatch.setattr(orch_mod, "complete", lambda messages, **kw: fake_completion(messages, **kw))
    o = orch_mod.Orchestrator()
    reply = o.handle_user_message("salut ça va")

    assert "Désolé" in reply
    sys_content = captured["messages"][0]["content"]
    assert "Mémoire persistante" in sys_content
    assert "cron */30" in sys_content
    assert "ghp_FAKE" in sys_content


def test_orchestrator_is_stateless_between_calls(fresh_db, monkeypatch):
    """Deux appels successifs ne doivent PAS partager l'historique conversationnel."""
    from agent import orchestrator as orch_mod

    seen_messages = []

    def fake_completion(messages, **kw):
        seen_messages.append([m for m in messages])
        return {"choices": [{"message": {"content": "ok", "tool_calls": None}}]}

    monkeypatch.setattr(orch_mod, "complete", lambda messages, **kw: fake_completion(messages, **kw))
    o = orch_mod.Orchestrator()
    o.handle_user_message("premier message")
    o.handle_user_message("second message")

    # Chaque appel démarre avec exactement [system, user] — pas de trace du tour précédent.
    assert len(seen_messages[0]) == 2
    assert len(seen_messages[1]) == 2
    assert seen_messages[0][1]["content"] == "premier message"
    assert seen_messages[1][1]["content"] == "second message"
    assert "premier message" not in seen_messages[1][0]["content"]
