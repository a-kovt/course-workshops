import argparse
import sys

from threads_and_locks.observability.logs import configure_logging
from threads_and_locks.observability.table_monitor import (
    TableMonitor,
    print_comparison,
    print_report,
)
from threads_and_locks.philosophers.strategies import STRATEGY_NAMES, make_strategy
from threads_and_locks.philosophers.table import Report, Table


def dinner(strategy: str, seats: int, seconds: float, *, print_ticks: bool) -> Report:
    table = Table(seats, make_strategy(strategy, seats))
    return table.run(seconds, TableMonitor(print_ticks=print_ticks))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the dining philosophers")
    parser.add_argument("strategy", nargs="?", default="all", choices=[*STRATEGY_NAMES, "all"])
    parser.add_argument("--seconds", type=float, default=5)
    parser.add_argument("--seats", type=int, default=5)
    args = parser.parse_args()

    configure_logging()

    if args.strategy != "all":
        report = dinner(args.strategy, args.seats, args.seconds, print_ticks=True)
        print_report(report)
        sys.exit(2 if report.deadlock else 0)

    reports = []
    for name in STRATEGY_NAMES:
        print(f"running {name} for {args.seconds:g} s")
        reports.append(dinner(name, args.seats, args.seconds, print_ticks=False))
    print_comparison(reports)


if __name__ == "__main__":
    main()
