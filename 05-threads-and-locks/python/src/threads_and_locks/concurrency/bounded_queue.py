import threading
from collections import deque


# A FIFO queue with a fixed capacity. put blocks while it is full, get blocks while it is empty.
class BoundedQueue[T]:
    def __init__(self, capacity: int) -> None:
        if capacity < 1:
            msg = "capacity must be at least 1"
            raise ValueError(msg)

        self._capacity = capacity
        self._items: deque[T] = deque()
        self._lock = threading.Lock()
        self._not_full = threading.Condition(self._lock)
        self._not_empty = threading.Condition(self._lock)

    def put(self, item: T) -> None:
        with self._not_full:
            # A loop, not an if, because the thread may wake up without a notify or another
            # producer may take the free slot between the notify and this check
            while len(self._items) >= self._capacity:
                self._not_full.wait()

            self._items.append(item)
            self._not_empty.notify()

    def try_put(self, item: T) -> bool:
        with self._lock:
            if len(self._items) >= self._capacity:
                return False

            self._items.append(item)
            self._not_empty.notify()
            return True

    def get(self) -> T:
        with self._not_empty:
            while not self._items:
                self._not_empty.wait()

            item = self._items.popleft()
            self._not_full.notify()
            return item

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    @property
    def capacity(self) -> int:
        return self._capacity
