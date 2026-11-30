import threading
import time

import pytest

from threads_and_locks.concurrency.bounded_queue import BoundedQueue


def test_items_leave_in_the_order_they_came() -> None:
    queue: BoundedQueue[int] = BoundedQueue(3)
    for item in (1, 2, 3):
        queue.put(item)

    assert [queue.get(), queue.get(), queue.get()] == [1, 2, 3]


def test_try_put_refuses_when_full() -> None:
    queue: BoundedQueue[int] = BoundedQueue(1)

    assert queue.try_put(1)
    assert not queue.try_put(2)
    assert len(queue) == 1


def test_put_waits_for_a_free_slot() -> None:
    queue: BoundedQueue[int] = BoundedQueue(1)
    queue.put(1)
    pushed = threading.Event()

    def producer() -> None:
        queue.put(2)
        pushed.set()

    thread = threading.Thread(target=producer)
    thread.start()
    assert not pushed.wait(0.05)

    assert queue.get() == 1
    thread.join()
    assert pushed.is_set()
    assert queue.get() == 2


def test_get_waits_for_an_item() -> None:
    queue: BoundedQueue[int] = BoundedQueue(1)
    threading.Timer(0.05, queue.put, args=(42,)).start()

    started = time.monotonic()
    assert queue.get() == 42
    assert time.monotonic() - started >= 0.04


def test_capacity_must_be_positive() -> None:
    with pytest.raises(ValueError, match="capacity"):
        BoundedQueue(0)
