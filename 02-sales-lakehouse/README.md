# Sales Lakehouse

Bronze, Silver and Gold layers over the TPC-H sample data in Databricks, a dashboard for a brand
manager and two notebooks on how Spark executes queries and what Delta Lake adds to plain files.

## Stack

| Layer    | Technology                                                 |
| -------- | ---------------------------------------------------------- |
| Platform | Databricks Free Edition, serverless compute, Unity Catalog |
| Data     | `samples.tpch`, Delta Lake, Parquet                        |
| Code     | PySpark, Spark SQL, Jupyter notebooks                      |
| Tooling  | AI/BI dashboards, Declarative Automation Bundles, uv, Ruff |

## Quick start

1. Create a [Databricks Free Edition](https://www.databricks.com/learn/free-edition) workspace.
2. **Workspace → Create → Git folder** with this repository.
3. Run the notebooks of `02-sales-lakehouse` in order.
4. **Dashboards → Create → Import dashboard from file** with `sales.lvdash.json`.

Or deploy the job and the dashboard with the Databricks CLI.

```sh
databricks bundle deploy
databricks bundle run sales_lakehouse
```

## Notebooks

| Notebook       | Topic                                                          |
| -------------- | -------------------------------------------------------------- |
| `01_bronze`    | Loading the source unchanged, reconciliation                   |
| `02_silver`    | Validation rules, quarantine, Delta constraints                |
| `03_gold`      | Aggregates for the dashboard, join pitfalls                    |
| `04_execution` | Plans, shuffles, partitions, join strategies, skew, salting    |
| `05_delta`     | Files in a volume, transactions, history, time travel, `MERGE` |
| `06_access`    | Unity Catalog grants, curated views, a column mask             |

Tables are created in `workspace.sales`.

## Tests

The helpers in `common.py` are tested on a local Spark, which needs Java 17 or 21.

```sh
uv run pytest
```

## How it works

```mermaid
flowchart LR
    S[(samples.tpch)] --> B[Bronze] --> V{rules}
    V --> SV[Silver] --> G[Gold] --> D[Dashboard]
    V --> Q[(quarantine)]
```
