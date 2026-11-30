import threading
import time

import pytest

from threads_and_locks.concurrency.thread_pool import ThreadPool


def test_every_task_runs_and_returns_its_result() -> None:
    with ThreadPool(workers=4, queue_capacity=2) as pool:
        results = [pool.submit(lambda i=i: i * i) for i in range(100)]

    assert [result.result() for result in results] == [i * i for i in range(100)]


def test_an_exception_reaches_the_future_and_the_worker_survives() -> None:
    def fail() -> int:
        msg = "boom"
        raise RuntimeError(msg)

    with ThreadPool(workers=1, queue_capacity=4) as pool:
        failed = pool.submit(fail)
        following = pool.submit(lambda: 7)

        with pytest.raises(RuntimeError, match="boom"):
            failed.result()
        assert following.result() == 7


def test_workers_run_tasks_at_the_same_time() -> None:
    workers = 4
    # Each task waits until all of them have started, which needs real concurrency
    barrier = threading.Barrier(workers, timeout=5)

    with ThreadPool(workers=workers, queue_capacity=workers) as pool:
        results = [pool.submit(barrier.wait) for _ in range(workers)]

    assert sorted(result.result() for result in results) == list(range(workers))


def test_shutdown_runs_the_queued_tasks_first() -> None:
    done: list[int] = []
    lock = threading.Lock()

    def task(i: int) -> None:
        time.sleep(0.001)
        with lock:
            done.append(i)

    pool = ThreadPool(workers=2, queue_capacity=64)
    for i in range(50):
        pool.submit(lambda i=i: task(i))
    pool.shutdown()

    assert len(done) == 50
    assert pool.stats().completed == 50
    with pytest.raises(RuntimeError, match="shutting down"):
        pool.submit(lambda: None)


def test_a_task_submitted_during_shutdown_either_runs_or_is_refused() -> None:
    for _ in range(200):
        pool = ThreadPool(workers=2, queue_capacity=4)
        accepted = []

        def produce(pool: ThreadPool = pool, accepted: list = accepted) -> None:
            for i in range(100):
                try:
                    accepted.append(pool.submit(lambda i=i: i))
                except RuntimeError:
                    return

        producer = threading.Thread(target=produce)
        producer.start()
        pool.shutdown()
        producer.join()

        for result in accepted:
            assert result.result(timeout=1) is not None
