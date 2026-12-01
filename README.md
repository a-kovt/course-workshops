# Workshops

Hands-on workshops for university courses. Each workshop is a self-contained project with its own
README.

## Workshops

| Workshop                                            | Course                             | Topic                                                                 |
| --------------------------------------------------- | ---------------------------------- | --------------------------------------------------------------------- |
| [Race Conditions](01-race-conditions/README.md)     | Web Interactions                   | Race conditions on a shared resource: locks, atomic updates, queues   |
| [Sales Lakehouse](02-sales-lakehouse/README.md)     | Distributed and Parallel Computing | Lakehouse layers, Spark execution, Delta Lake                         |
| [Rental Prices](03-rental-prices/README.md)         | Distributed and Parallel Computing | A data pipeline job, a price model, dashboards                        |
| [Port Streaming](04-port-streaming/README.md)       | Distributed and Parallel Computing | Auto Loader, watermarks, event-time windows                           |
| [Threads and Locks](05-threads-and-locks/README.md) | Distributed and Parallel Computing | A thread pool, the dining philosophers, C++26 and Python              |
| [Port Congestion](06-port-congestion/README.md)     | Distributed and Parallel Computing | Real AIS data in batch: quality rules, H3 zones, port calls, Spark ML |

## Repository layout

<pre>
.
├── <a href="01-race-conditions/README.md">01-race-conditions/</a>   Docker Compose
│   ├── backend/
│   ├── frontend/
│   ├── infra/
│   └── load/
├── <a href="02-sales-lakehouse/README.md">02-sales-lakehouse/</a>   Databricks notebooks
├── <a href="03-rental-prices/README.md">03-rental-prices/</a>     Databricks notebooks
├── <a href="04-port-streaming/README.md">04-port-streaming/</a>    Databricks notebooks
├── <a href="05-threads-and-locks/README.md">05-threads-and-locks/</a> C++ and Python
│   ├── cpp/
│   └── python/
├── <a href="06-port-congestion/README.md">06-port-congestion/</a>   real data, local download and Databricks
│   ├── ingest/
│   └── lakehouse/
└── .github/
    ├── workflows/      one CI workflow per workshop
    └── dependabot.yml
</pre>

## Requirements

- Docker with Compose, or a [Databricks Free Edition](https://www.databricks.com/learn/free-edition)
  workspace for the Databricks workshops.
- [uv](https://docs.astral.sh/uv/) and Node.js 26 for local development, GCC 16, CMake 3.30 and Ninja
  for C++.

## Conventions

- Each workshop has its own folder with a `README.md` and a CI workflow in
  `.github/workflows/<workshop>.yml` that runs when the folder changes.
- Docker workshops have a `compose.yaml`, Databricks workshops a `databricks.yml` bundle, C++
  projects CMake presets.
- Python projects use uv and Ruff, services also ty, frontend projects use npm, ESLint, Prettier
  and Vitest.
- Dependencies are pinned in lock files and updated by Dependabot.
