from core import router


def test_router_alerts_above_threshold():
    d = router.route(9)
    assert d.alert is True
    assert d.store is True


def test_router_recaps_below_threshold():
    d = router.route(3)
    assert d.alert is False
    assert d.store is True
