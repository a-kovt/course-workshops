import threading

NOBODY = -1


# A lock that remembers who holds it, so a monitor can draw the wait-for graph
class Fork:
    def __init__(self, fork_id: int) -> None:
        self.id = fork_id
        self._lock = threading.Lock()
        self._holder = NOBODY

    @property
    def holder(self) -> int:
        return self._holder

    # Waits until the fork is free. Returns False if the stop event is set first.
    def take(self, philosopher: int, stop: threading.Event) -> bool:
        while not stop.is_set():
            if self._lock.acquire(timeout=0.01):
                self._holder = philosopher
                return True
        return False

    def try_take(self, philosopher: int) -> bool:
        if not self._lock.acquire(blocking=False):
            return False
        self._holder = philosopher
        return True

    def put_down(self) -> None:
        self._holder = NOBODY
        self._lock.release()
