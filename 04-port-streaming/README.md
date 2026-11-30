# Port Streaming

Streaming queries on Databricks over a simulated feed of ship positions near four ports. Files land
in a volume hour by hour, Auto Loader picks them up, watermarks handle late and repeated positions,
and event-time windows measure how many ships wait at the anchorage and for how long.

## Stack

| Layer    | Technology                                                                |
| -------- | ------------------------------------------------------------------------- |
| Platform | Databricks Free Edition, serverless compute, Unity Catalog, volumes       |
| Data     | Synthetic AIS-like positions as JSON files, Delta Lake                    |
| Code     | Spark Structured Streaming, Auto Loader, PySpark, Jupyter notebooks       |
| Tooling  | Lakeflow Jobs, AI/BI dashboards, Declarative Automation Bundles, uv, Ruff |

## Quick start

1. Create a [Databricks Free Edition](https://www.databricks.com/learn/free-edition) workspace.
2. **Workspace → Create → Git folder** with this repository.
3. Run `00_generate` to `03_gold` in order, then `04_check`.
4. Run `00_generate` to `03_gold` again to release and process the next hours.
5. **Dashboards → Create → Import dashboard from file** with `ports.lvdash.json`.

Or deploy the job and the dashboard with the Databricks CLI.

```sh
databricks bundle deploy
databricks bundle run port_streaming --params hours=24
```

## Notebooks

| Notebook      | Topic                                                        |
| ------------- | ------------------------------------------------------------ |
| `00_generate` | A feed with duplicates and late positions, reference results |
| `01_bronze`   | Auto Loader, checkpoints, `availableNow`                     |
| `02_silver`   | Event time, watermark, deduplication, stream-static join     |
| `03_gold`     | Tumbling and session windows, append mode                    |
| `04_check`    | Streaming results against the reference                      |

Tables are created in `workspace.ports`, files in `/Volumes/workspace/ports/landing`.

## Tests

The helpers in `common.py` are tested on a local Spark, which needs Java 17 or 21.

```sh
uv run pytest
```

## How it works

```mermaid
flowchart LR
    G[generator] --> F[(JSON files)] --> B[Bronze] --> S[Silver] --> O[Gold occupancy]
    S --> W[Gold waits] --> D[Dashboard]
    O --> D
```

To start over, or after changing the logic of a stream, drop the schema `workspace.ports`. This
also removes the checkpoints in its volume.
