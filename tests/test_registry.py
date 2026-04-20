from tools.registry import ToolRegistry


def test_registry_autodiscovers_all_tools():
    reg = ToolRegistry()
    names = {s["function"]["name"] for s in reg.schemas}
    expected = {
        "list_directory",
        "read_file",
        "write_file",
        "patch_file",
        "delete_file",
        "clear_directory",
        "test_script",
        "promote_script",
        "unpromote_script",
        "query_sources",
        "query_events",
        "remember",
        "forget",
    }
    assert expected.issubset(names)


def test_registry_dispatch_unknown():
    reg = ToolRegistry()
    try:
        reg.dispatch("nope", {})
    except KeyError:
        return
    raise AssertionError("devrait lever KeyError")
