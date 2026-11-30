import logging
import threading

log = logging.getLogger("pool")


# Counts tasks and busy time per worker and logs when a worker stops
class PoolMetrics:
    def __init__(self, workers: int) -> None:
        self._lock = threading.Lock()
        self._tasks = [0] * workers
        self._busy = [0.0] * workers

    def on_task_finished(self, worker: int, busy_seconds: float) -> None:
        with self._lock:
            self._tasks[worker] += 1
            self._busy[worker] += busy_seconds

    def on_worker_stopped(self, worker: int) -> None:
        log.info("worker %d stopped after %d tasks", worker, self._tasks[worker])

    def print_summary(self, wall_seconds: float) -> None:
        print(f"{'worker':>6} {'tasks':>7} {'busy':>6}")
        for worker, (tasks, busy) in enumerate(zip(self._tasks, self._busy, strict=True)):
            print(f"{worker:>6} {tasks:>7} {100 * busy / wall_seconds:>5.0f}%")
