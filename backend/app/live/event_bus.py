import threading
import time


class LiveRoundEventBus:
    # Generous margin, always larger than any real PLAYBACK_SECONDS — used by
    # fast_forward() to push published_at far enough into the past that every
    # event's due time (published_at + (minute/90)*PLAYBACK_SECONDS) has
    # already passed, regardless of the event's minute.
    _FAST_FORWARD_MARGIN_SECONDS = 3600.0

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._round_index: int | None = None
        self._events: list[dict] = []
        self._published_at: float | None = None

    def publish(self, round_index: int, events: list[dict]) -> None:
        with self._lock:
            self._round_index = round_index
            self._events = list(events)
            self._published_at = time.monotonic()

    def fast_forward(self, round_index: int) -> None:
        """Make every already-published event for `round_index` immediately
        due — used when a round is finalized (results calculated) before the
        live playback window has fully elapsed, so the SSE stream stops
        trickling events in after the round is already over (#30)."""
        with self._lock:
            if self._round_index != round_index:
                return
            self._published_at = time.monotonic() - self._FAST_FORWARD_MARGIN_SECONDS

    def get_latest(self) -> tuple[int | None, list[dict], float | None]:
        with self._lock:
            return self._round_index, list(self._events), self._published_at


event_bus = LiveRoundEventBus()
