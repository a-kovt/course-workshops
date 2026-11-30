import pytest

from threads_and_locks.philosophers.strategies import make_strategy
from threads_and_locks.philosophers.table import Snapshot, State, Table, Timing, find_wait_cycle


def test_a_cycle_when_everyone_holds_the_left_fork() -> None:
    snapshot = Snapshot(0, [State.HUNGRY] * 5, [0, 1, 2, 3, 4], [0] * 5)

    assert len(find_wait_cycle(snapshot)) == 5


def test_no_cycle_while_someone_eats() -> None:
    states = [State.EATING] + [State.HUNGRY] * 4
    snapshot = Snapshot(0, states, [0, 0, 2, 3, 4], [0] * 5)

    assert find_wait_cycle(snapshot) == []


def test_naive_deadlocks_when_everyone_is_hungry_at_once() -> None:
    # No thinking and a slow reach: all philosophers grab the left fork together
    table = Table(5, make_strategy("naive", 5), Timing(think=0, eat=0.01, reach=0.05))

    report = table.run(10)

    assert report.deadlock
    assert report.elapsed < 5


@pytest.mark.parametrize("strategy", ["ordered", "waiter", "backoff"])
def test_other_strategies_never_deadlock_and_feed_everyone(strategy: str) -> None:
    # Without any thinking an unfair lock lets a neighbour starve, so give everyone a pause
    table = Table(5, make_strategy(strategy, 5), Timing(think=0.01, eat=0.01, reach=0.005))

    report = table.run(2)

    assert not report.deadlock
    assert min(report.meals) > 0


def test_unknown_strategy_is_rejected() -> None:
    with pytest.raises(ValueError, match="telepathy"):
        make_strategy("telepathy", 5)
