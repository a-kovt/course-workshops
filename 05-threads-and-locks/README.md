# Threads and Locks

A thread pool on a bounded blocking queue and the dining philosophers with four ways to pick up
forks, written in C++26 and in Python. Logs, per-worker metrics, a state table and a wait-for graph
show what the threads do.

## Stack

| Part    | Technology                                                                |
| ------- | ------------------------------------------------------------------------- |
| C++     | C++26, GCC 16, CMake presets, Ninja, Catch2                               |
| Python  | Python 3.15 (also free-threaded 3.15t), `threading`, `concurrent.futures` |
| Tooling | uv, Ruff, ty, pytest, clang-format                                        |

## Quick start

C++ needs GCC 16 (or another compiler with C++26), CMake 3.30 and Ninja.

```sh
cd cpp
cmake --preset release
cmake --build --preset release
ctest --preset release

build/release/apps/pool_demo 8          # workers, queue capacity, chunks
build/release/apps/dining_philosophers naive 10
build/release/apps/dining_philosophers all 5
```

Python needs [uv](https://docs.astral.sh/uv/).

```sh
cd python
uv run pool-demo --workers 8
uv run --python 3.15t pool-demo --workers 8    # the same without the GIL
uv run dining-philosophers naive --seconds 10
uv run dining-philosophers all
uv run pytest
```

## Layout

| Part                         | C++                  | Python                            |
| ---------------------------- | -------------------- | --------------------------------- |
| Bounded queue, thread pool   | `libs/concurrency`   | `threads_and_locks/concurrency`   |
| Forks, strategies, the table | `libs/philosophers`  | `threads_and_locks/philosophers`  |
| Logs, metrics, monitors      | `libs/observability` | `threads_and_locks/observability` |
| Programs                     | `apps`               | `threads_and_locks/apps`          |
| Tests                        | `tests`              | `tests`                           |

The logic reports through observer interfaces, so it knows nothing about logs or output.

## How it works

**Thread pool.** Workers take tasks from a bounded queue. A full queue blocks `submit`, so a fast
producer slows down to the speed of the workers. `shutdown` puts one poison pill per worker behind
the queued tasks, so every task still runs before the workers stop.

**Dining philosophers.** Five philosophers share five forks, and each needs both neighbouring forks
to eat.

| Strategy  | Idea                                            | Result                                |
| --------- | ----------------------------------------------- | ------------------------------------- |
| `naive`   | left fork, then right fork                      | sooner or later a deadlock            |
| `ordered` | the fork with the smaller id first              | no circular wait, no deadlock         |
| `waiter`  | a semaphore lets in at most four philosophers   | at least one philosopher always eats  |
| `backoff` | put the left fork back if the right one is busy | no deadlock, a philosopher may starve |

The table checks the wait-for graph every 100 ms. A cycle that lasts over a second is reported as a
deadlock, with who holds which fork.
