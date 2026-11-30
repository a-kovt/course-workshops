import logging
from collections.abc import Sequence

from threads_and_locks.philosophers.table import Report, Snapshot

log = logging.getLogger("table")


# Prints the state of every philosopher on each tick (T thinking, H hungry, E eating)
# and the wait-for cycle when the table deadlocks
class TableMonitor:
    def __init__(self, *, print_ticks: bool) -> None:
        self._print_ticks = print_ticks

    def on_tick(self, snapshot: Snapshot) -> None:
        if self._print_ticks:
            states = " ".join(snapshot.states)
            print(f"{snapshot.elapsed:>6.1f}s | {states} | meals {snapshot.meals}")

    def on_deadlock(self, snapshot: Snapshot, cycle: list[int]) -> None:
        log.warning("deadlock: a wait-for cycle of %d philosophers lasts over a second", len(cycle))

        seats = len(snapshot.states)
        for philosopher in cycle:
            following = (philosopher + 1) % seats
            log.warning(
                "philosopher %d holds fork %d and waits for fork %d, held by philosopher %d",
                philosopher,
                philosopher,
                following,
                snapshot.fork_holders[following],
            )


def print_report(report: Report) -> None:
    stopped = ", stopped by a deadlock" if report.deadlock else ""
    print(f"\nstrategy {report.strategy}, {report.elapsed:.1f} s{stopped}")
    print(f"{'philosopher':>11} {'meals':>6} {'longest wait':>13}")

    for seat, (meals, wait) in enumerate(zip(report.meals, report.longest_wait, strict=True)):
        print(f"{seat:>11} {meals:>6} {wait * 1000:>11.0f}ms")


# The worst-fed philosopher's share of the best-fed one's meals, where 1 is perfectly fair
def fairness(report: Report) -> float:
    most = max(report.meals)
    return min(report.meals) / most if most else 0.0


def print_comparison(reports: Sequence[Report]) -> None:
    print(f"\n{'strategy':<8} {'meals':>6} {'fairness':>9} {'longest wait':>13} {'deadlock':>9}")

    for report in reports:
        longest = max(report.longest_wait) * 1000
        deadlock = "yes" if report.deadlock else "no"
        print(
            f"{report.strategy:<8} {sum(report.meals):>6} {fairness(report):>9.2f} "
            f"{longest:>11.0f}ms {deadlock:>9}"
        )
