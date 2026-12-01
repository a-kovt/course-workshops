# Port Congestion

Real AIS positions of ships from the NOAA archive turned into port calls and waiting times in
Savannah, Oakland and Seattle, September 2021 against September 2025. A batch lakehouse on
Databricks with data quality rules, H3 zones, a star schema, a Spark ML model and a declarative
pipeline as an alternative to the notebooks.

## Stack

| Part      | Technology                                                                         |
| --------- | ---------------------------------------------------------------------------------- |
| Download  | Python 3.15 standard library (`compression.zstd`, `concurrent.futures`), uv        |
| Platform  | Databricks Free Edition, serverless compute, Unity Catalog, volumes                |
| Code      | PySpark, Spark SQL, H3 functions, Spark ML, MLflow, Lakeflow Declarative Pipelines |
| Reporting | AI/BI dashboards, matplotlib                                                       |
| Tooling   | Lakeflow Jobs, Declarative Automation Bundles, Ruff, ty, pytest                    |

## Quick start

1. Download the data on your computer. Databricks Free Edition cannot reach the NOAA servers.

   ```sh
   cd ingest
   uv run port-ingest days 2021-09-01 2021-09-14
   uv run port-ingest days 2025-09-01 2025-09-14
   ```

   Each day is about 240 MB to download and 7 MB after filtering. The files and `manifest.json`
   land in `data/raw`.

2. In Databricks, **Workspace → Create → Git folder** with this repository and run
   `lakehouse/00_verify`. It creates the volume and stops with a request for the files.
3. Upload everything from `data/raw` into **Catalog → workspace → congestion → raw**.
4. Run the notebooks of `lakehouse` from `00_verify` to `06_wait_model`, or the `port-congestion`
   job.
5. **Dashboards → Create → Import dashboard from file** with `lakehouse/congestion.lvdash.json`.

Or deploy the job, the pipeline and the dashboard with the Databricks CLI.

```sh
cd lakehouse
databricks bundle deploy
databricks bundle run port_congestion
```

## Notebooks

| Notebook        | Topic                                                            |
| --------------- | ---------------------------------------------------------------- |
| `00_verify`     | Checksums of the uploaded files                                  |
| `01_bronze`     | Auto Loader as a batch run                                       |
| `02_silver`     | Hard and soft quality rules, jumps over a window, quality report |
| `03_zones`      | Official and data-derived zones as H3 cells, dimension tables    |
| `04_port_calls` | Stays as gaps and islands, port calls, waiting times             |
| `05_congestion` | Ships at anchor per hour and day, 2021 against 2025              |
| `06_wait_model` | Wait prediction with Spark ML, a time-based split, MLflow        |
| `pipeline/`     | The same Bronze and Silver as a Lakeflow Declarative Pipeline    |

Tables are created in `workspace.congestion`, the pipeline writes to `workspace.congestion_pipeline`.
The job has a file arrival trigger on the volume, paused by default.

## Tests

```sh
cd ingest && uv run pytest
cd lakehouse && uv run pytest     # needs Java 17 or 21
```

## How it works

```mermaid
flowchart LR
    N[(NOAA daily files)] --> I[ingest] --> V[(volume raw)] --> B[Bronze] --> S[Silver]
    S --> Z[zones] --> C[port calls] --> G[congestion] --> D[Dashboard]
    C --> M[wait model]
    V --> P[declarative pipeline]
```

Official anchorages come from the NOAA anchorage areas (`zones/anchorages.geojson`, rebuilt with
`uv run port-ingest anchorages`). The ports are defined in `ports.json`.
