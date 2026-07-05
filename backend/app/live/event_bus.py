import threading
import time


class LiveRoundEventBus:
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

    def get_latest(self) -> tuple[int | None, list[dict], float | None]:
        with self._lock:
            return self._round_index, list(self._events), self._published_at


event_bus = LiveRoundEventBus()
