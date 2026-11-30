import os
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from typing import Protocol, Self

from threads_and_locks.concurrency.bounded_queue import BoundedQueue


class PoolObserver(Protocol):
    def on_task_finished(self, worker: int, busy_seconds: float) -> None: ...
    def on_worker_stopped(self, worker: int) -> None: ...


@dataclass(frozen=True)
class PoolStats:
    submitted: int
    completed: int
    queued: int


class _Silent:
    def on_task_finished(self, worker: int, busy_seconds: float) -> None:
        pass

    def on_worker_stopped(self, worker: int) -> None:
        pass


type _Job = Callable[[], None]


# Worker threads that take tasks from a bounded queue. A full queue blocks submit, so producers
# slow down instead of piling up work in memory.
class ThreadPool:
    def __init__(
        self,
        workers: int = os.cpu_count() or 1,
        queue_capacity: int = 64,
        observer: PoolObserver | None = None,
    ) -> None:
        if workers < 1:
            msg = "a pool needs at least one worker"
            raise ValueError(msg)

        # None is the poison pill: a worker that takes it stops
        self._queue: BoundedQueue[_Job | None] = BoundedQueue(queue_capacity)
        self._observer = observer or _Silent()
        self._lock = threading.Lock()
        # Held while checking the stop flag and queueing, so no task can land behind the pills
        self._submit_lock = threading.Lock()
        self._submitted = 0
        self._completed = 0
        self._stopping = False
        self._threads = [
            threading.Thread(target=self._work, args=(worker,), name=f"worker-{worker}")
            for worker in range(workers)
        ]
        for thread in self._threads:
            thread.start()

    def submit[R](self, function: Callable[[], R]) -> Future[R]:
        future: Future[R] = Future()

        def job() -> None:
            if not future.set_running_or_notify_cancel():
                return
            try:
                future.set_result(function())
            except Exception as error:  # noqa: BLE001 - the error belongs to the caller
                future.set_exception(error)

        with self._submit_lock:
            if self._stopping:
                msg = "the pool is shutting down"
                raise RuntimeError(msg)

            with self._lock:
                self._submitted += 1
            self._queue.put(job)

        return future

    # Runs the tasks already queued, then stops every worker and waits for it
    def shutdown(self) -> None:
        with self._submit_lock:
            if self._stopping:
                return
            self._stopping = True

            for _ in self._threads:
                self._queue.put(None)

        for thread in self._threads:
            thread.join()

    def stats(self) -> PoolStats:
        with self._lock:
            return PoolStats(self._submitted, self._completed, len(self._queue))

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.shutdown()

    def _work(self, worker: int) -> None:
        while (job := self._queue.get()) is not None:
            started = time.perf_counter()
            job()
            busy = time.perf_counter() - started

            with self._lock:
                self._completed += 1
            self._observer.on_task_finished(worker, busy)

        self._observer.on_worker_stopped(worker)
