import random
import threading
import time
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from threads_and_locks.philosophers.fork import NOBODY, Fork
from threads_and_locks.philosophers.strategies import Seat, Strategy

MIN_SEATS = 2
TICK_SECONDS = 0.1
DEADLOCK_AFTER_SECONDS = 1.0


class State(StrEnum):
    THINKING = "T"
    HUNGRY = "H"
    EATING = "E"


@dataclass(frozen=True)
class Timing:
    think: float = 0.04
    eat: float = 0.04
    reach: float = 0.01


@dataclass(frozen=True)
class Snapshot:
    elapsed: float
    states: list[State]
    fork_holders: list[int]
    meals: list[int]


@dataclass
class Report:
    strategy: str
    elapsed: float = 0.0
    meals: list[int] = field(default_factory=list)
    longest_wait: list[float] = field(default_factory=list)
    deadlock: bool = False


class TableObserver(Protocol):
    def on_tick(self, snapshot: Snapshot) -> None: ...
    def on_deadlock(self, snapshot: Snapshot, cycle: list[int]) -> None: ...


# Philosophers in a wait-for cycle: each one is hungry and waits for a fork held by the next.
# Empty if there is no cycle.
def find_wait_cycle(snapshot: Snapshot) -> list[int]:
    seats = len(snapshot.states)

    # Philosopher i sits between fork i and fork i + 1. A hungry philosopher waits for whichever
    # of the two forks someone else holds.
    def waits_for(philosopher: int) -> int:
        for fork in (philosopher, (philosopher + 1) % seats):
            holder = snapshot.fork_holders[fork]
            if holder not in {NOBODY, philosopher}:
                return holder
        return NOBODY

    for start in range(seats):
        path: list[int] = []
        current = start

        while current != NOBODY and snapshot.states[current] is State.HUNGRY:
            if current in path:
                return path[path.index(current) :]
            path.append(current)
            current = waits_for(current)

    return []


class Table:
    def __init__(self, seats: int, strategy: Strategy, timing: Timing | None = None) -> None:
        if seats < MIN_SEATS:
            msg = "a table needs at least two seats"
            raise ValueError(msg)

        self._strategy = strategy
        self._timing = timing or Timing()
        self._forks = [Fork(fork) for fork in range(seats)]
        self._states = [State.THINKING] * seats
        self._meals = [0] * seats
        self._longest_wait = [0.0] * seats
        self._hungry_since = [0.0] * seats
        self._started = time.monotonic()

    # Runs the dinner until the time is up or a wait-for cycle lasts longer than a second
    def run(self, seconds: float, observer: TableObserver | None = None) -> Report:
        self._started = time.monotonic()
        deadline = self._started + seconds
        stop = threading.Event()
        philosophers = [
            threading.Thread(target=self._dine, args=(seat, stop), name=f"philosopher-{seat}")
            for seat in range(len(self._forks))
        ]
        for thread in philosophers:
            thread.start()

        report = Report(self._strategy.name)
        cycle_since: float | None = None

        while time.monotonic() < deadline:
            time.sleep(TICK_SECONDS)
            picture = self.snapshot()
            if observer:
                observer.on_tick(picture)

            # A cycle that lasts across many ticks is a deadlock, not two philosophers passing by
            cycle = find_wait_cycle(picture)
            now = time.monotonic()
            if not cycle:
                cycle_since = None
            elif cycle_since is None:
                cycle_since = now
            elif now - cycle_since >= DEADLOCK_AFTER_SECONDS:
                report.deadlock = True
                if observer:
                    observer.on_deadlock(picture, cycle)
                break

        final = self.snapshot()
        stopped = time.monotonic()
        report.elapsed = final.elapsed
        report.meals = final.meals
        report.longest_wait = [
            max(wait, stopped - since) if state is State.HUNGRY else wait
            for wait, since, state in zip(
                self._longest_wait, self._hungry_since, final.states, strict=True
            )
        ]

        stop.set()
        for thread in philosophers:
            thread.join()
        return report

    def snapshot(self) -> Snapshot:
        return Snapshot(
            elapsed=time.monotonic() - self._started,
            states=list(self._states),
            fork_holders=[fork.holder for fork in self._forks],
            meals=list(self._meals),
        )

    def _dine(self, philosopher: int, stop: threading.Event) -> None:
        seat = Seat(
            philosopher=philosopher,
            left=self._forks[philosopher],
            right=self._forks[(philosopher + 1) % len(self._forks)],
            reach=self._timing.reach,
        )
        rng = random.Random(philosopher)

        while not stop.is_set():
            self._states[philosopher] = State.THINKING
            time.sleep(self._timing.think * rng.uniform(0.5, 1.5))

            self._hungry_since[philosopher] = time.monotonic()
            self._states[philosopher] = State.HUNGRY
            if not self._strategy.pick_up(seat, stop):
                break

            waited = time.monotonic() - self._hungry_since[philosopher]
            self._longest_wait[philosopher] = max(self._longest_wait[philosopher], waited)

            self._states[philosopher] = State.EATING
            self._meals[philosopher] += 1
            time.sleep(self._timing.eat * rng.uniform(0.5, 1.5))
            self._strategy.put_down(seat)

        self._states[philosopher] = State.THINKING
