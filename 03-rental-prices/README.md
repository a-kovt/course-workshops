# Rental Prices

A Databricks job that turns raw [Inside Airbnb](https://insideairbnb.com/get-the-data/) files of
any city into Bronze, Silver and Gold tables, a price model trained on two cities and tested on a
third and tracked in MLflow, and a dashboard.

## Stack

| Layer    | Technology                                                                |
| -------- | ------------------------------------------------------------------------- |
| Platform | Databricks Free Edition, serverless compute, Unity Catalog                |
| Data     | Inside Airbnb `listings.csv.gz` (CC BY 4.0), volumes, Delta Lake          |
| Code     | PySpark, Spark SQL, scikit-learn, MLflow, Jupyter notebooks               |
| Tooling  | Lakeflow Jobs, AI/BI dashboards, Declarative Automation Bundles, uv, Ruff |

## Quick start

1. Create a [Databricks Free Edition](https://www.databricks.com/learn/free-edition) workspace.
2. **Workspace → Create → Git folder** with this repository.
3. Run `00_download`. It downloads the snapshots pinned in `cities.json` and checks their SHA-256
   sums, or the latest ones with the `snapshots` widget set to `latest`.
4. Run `01_bronze` to `04_checks` for each city, then `05_price_model`, or run the `all-cities` job.
5. **Dashboards → Create → Import dashboard from file** with `rentals.lvdash.json`.

Or deploy the jobs and the dashboard with the Databricks CLI.

```sh
databricks bundle deploy
databricks bundle run all_cities
```

## Notebooks

| Notebook         | Topic                                                                         |
| ---------------- | ----------------------------------------------------------------------------- |
| `00_download`    | Pinned snapshots with checksums as raw files in a volume                      |
| `01_bronze`      | Loading a CSV file as text                                                    |
| `02_silver`      | Types, rules, quarantine, duplicates, outliers                                |
| `03_gold`        | Model features, market metrics, table comments                                |
| `04_checks`      | Checks that stop the job, history of every check                              |
| `05_price_model` | Spark baseline, gradient boosting, input shift, MLflow and the model registry |

Tables are created in `workspace.rentals`, raw files in `/Volumes/workspace/rentals/raw`.

## Tests

The helpers in `common.py` are tested on a local Spark, which needs Java 17 or 21, and the model
in `price_model.py` with a local MLflow.

```sh
uv run pytest
```

## How it works

```mermaid
flowchart LR
    F[(raw files)] --> B[Bronze] --> S[Silver] --> G[Gold] --> C{checks}
    G --> M[price model]
    G & M --> D[Dashboard]
```
