import time

from app.live.event_bus import LiveRoundEventBus


def test_get_latest_before_any_publish_returns_empty():
    bus = LiveRoundEventBus()
    round_index, events, published_at = bus.get_latest()
    assert round_index is None
    assert events == []
    assert published_at is None


def test_publish_then_get_latest_returns_published_events_and_timestamp(monkeypatch):
    bus = LiveRoundEventBus()
    monkeypatch.setattr(time, "monotonic", lambda: 1000.0)
    bus.publish(1, [{"event_type": "goal"}])

    round_index, events, published_at = bus.get_latest()
    assert round_index == 1
    assert events == [{"event_type": "goal"}]
    assert published_at == 1000.0


def test_publish_replaces_previous_round_entirely():
    bus = LiveRoundEventBus()
    bus.publish(1, [{"event_type": "goal"}])
    bus.publish(2, [{"event_type": "assist"}])
    round_index, events, _ = bus.get_latest()
    assert round_index == 2
    assert events == [{"event_type": "assist"}]


def test_get_latest_returns_a_copy_not_the_internal_list():
    bus = LiveRoundEventBus()
    bus.publish(1, [{"event_type": "goal"}])
    _, events, _ = bus.get_latest()
    events.append({"event_type": "injected"})
    _, events_again, _ = bus.get_latest()
    assert events_again == [{"event_type": "goal"}]
