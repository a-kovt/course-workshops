import random
import threading
import time
from dataclasses import dataclass
from typing import Protocol

from threads_and_locks.philosophers.fork import Fork


@dataclass(frozen=True)
class Seat:
    philosopher: int
    left: Fork
    right: Fork
    # Time to reach the second fork after the first one. A longer reach makes a deadlock likelier.
    reach: float


class Strategy(Protocol):
    name: str

    # Takes both forks. Returns False, holding nothing, if the stop event is set.
    def pick_up(self, seat: Seat, stop: threading.Event) -> bool: ...

    def put_down(self, seat: Seat) -> None: ...


def _take_in_order(seat: Seat, first: Fork, second: Fork, stop: threading.Event) -> bool:
    if not first.take(seat.philosopher, stop):
        return False

    time.sleep(seat.reach)

    if not second.take(seat.philosopher, stop):
        first.put_down()
        return False
    return True


def _put_down_both(seat: Seat) -> None:
    seat.right.put_down()
    seat.left.put_down()


# Left fork, then right fork. All philosophers can hold their left fork at once and wait for the
# right one forever: mutual exclusion, hold and wait, no preemption and a circular wait.
class Naive:
    name = "naive"

    def pick_up(self, seat: Seat, stop: threading.Event) -> bool:
        return _take_in_order(seat, seat.left, seat.right, stop)

    def put_down(self, seat: Seat) -> None:
        _put_down_both(seat)


# The fork with the smaller id first. A global order of resources breaks the circular wait.
class Ordered:
    name = "ordered"

    def pick_up(self, seat: Seat, stop: threading.Event) -> bool:
        first, second = sorted((seat.left, seat.right), key=lambda fork: fork.id)
        return _take_in_order(seat, first, second, stop)

    def put_down(self, seat: Seat) -> None:
        _put_down_both(seat)


# A waiter lets at most N - 1 philosophers reach for forks, so at least one gets both
class Waiter:
    name = "waiter"

    def __init__(self, seats: int) -> None:
        self._places = threading.Semaphore(seats - 1)

    def pick_up(self, seat: Seat, stop: threading.Event) -> bool:
        while not self._places.acquire(timeout=0.01):
            if stop.is_set():
                return False

        if _take_in_order(seat, seat.left, seat.right, stop):
            return True

        self._places.release()
        return False

    def put_down(self, seat: Seat) -> None:
        _put_down_both(seat)
        self._places.release()


# Take the left fork, try the right one, and if it is busy put the left one back and retry after
# a random pause. Nobody holds a fork while waiting, but an unlucky philosopher may starve.
class Backoff:
    name = "backoff"

    def pick_up(self, seat: Seat, stop: threading.Event) -> bool:
        while seat.left.take(seat.philosopher, stop):
            time.sleep(seat.reach)

            if seat.right.try_take(seat.philosopher):
                return True

            seat.left.put_down()
            time.sleep(random.uniform(0.001, 0.02))
        return False

    def put_down(self, seat: Seat) -> None:
        _put_down_both(seat)


STRATEGY_NAMES = ("naive", "ordered", "waiter", "backoff")


def make_strategy(name: str, seats: int) -> Strategy:
    match name:
        case "naive":
            return Naive()
        case "ordered":
            return Ordered()
        case "waiter":
            return Waiter(seats)
        case "backoff":
            return Backoff()
        case _:
            msg = f"unknown strategy {name!r}"
            raise ValueError(msg)
