import argparse
import logging
import math
import os
import sys
import time

from threads_and_locks.concurrency.thread_pool import ThreadPool
from threads_and_locks.observability.logs import configure_logging
from threads_and_locks.observability.pool_metrics import PoolMetrics

LIMIT = 1_000_000

log = logging.getLogger("demo")


def count_primes(start: int, stop: int) -> int:
    return sum(
        1
        for n in range(max(start, 2), stop)
        if all(n % divisor for divisor in range(2, math.isqrt(n) + 1))
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Count primes on a thread pool")
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--queue", type=int, default=8)
    parser.add_argument("--chunks", type=int, default=100)
    args = parser.parse_args()

    configure_logging()
    gil = "on" if sys._is_gil_enabled() else "off"  # noqa: SLF001 - the only way to ask
    log.info(
        "counting primes below %d in %d chunks on %d workers, queue of %d, GIL %s",
        LIMIT,
        args.chunks,
        args.workers,
        args.queue,
        gil,
    )

    metrics = PoolMetrics(args.workers)
    started = time.perf_counter()

    with ThreadPool(args.workers, args.queue, metrics) as pool:
        step = LIMIT // args.chunks
        # submit blocks while the queue is full, so the producer runs at the speed of the workers
        results = [
            pool.submit(lambda start=start: count_primes(start, min(start + step, LIMIT)))
            for start in range(0, LIMIT, step)
        ]
        log.info("all chunks submitted, %d still queued", pool.stats().queued)
        primes = sum(result.result() for result in results)

    wall = time.perf_counter() - started
    log.info("%d primes in %.0f ms", primes, wall * 1000)
    metrics.print_summary(wall)


if __name__ == "__main__":
    main()
