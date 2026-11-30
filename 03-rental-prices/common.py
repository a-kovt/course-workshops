import hashlib
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path

from pyspark.sql import Column, DataFrame, SparkSession
from pyspark.sql import functions as F

CATALOG = "workspace"
SCHEMA = "rentals"
RAW = f"/Volumes/{CATALOG}/{SCHEMA}/raw"
LISTINGS_PAGE = "https://insideairbnb.com/get-the-data/"
CITIES_FILE = Path(__file__).with_name("cities.json")

BRONZE = f"{CATALOG}.{SCHEMA}.bronze_listings"
SILVER = f"{CATALOG}.{SCHEMA}.silver_listings"
QUARANTINE = f"{CATALOG}.{SCHEMA}.quarantine_listings"
FEATURES = f"{CATALOG}.{SCHEMA}.gold_listing_features"
CITY_METRICS = f"{CATALOG}.{SCHEMA}.gold_city_metrics"
DISTRICT_METRICS = f"{CATALOG}.{SCHEMA}.gold_district_metrics"
PREDICTIONS = f"{CATALOG}.{SCHEMA}.gold_price_predictions"
MODEL_METRICS = f"{CATALOG}.{SCHEMA}.gold_model_metrics"
RUN_LOG = f"{CATALOG}.{SCHEMA}.run_log"
QUALITY_CHECKS = f"{CATALOG}.{SCHEMA}.quality_checks"

# Columns that are derived from the price or reveal whether a price exists
LEAKAGE = [
    "estimated_revenue_l365d",
    "estimated_occupancy_l365d",
    "price_quote_price_per_night",
    "price_quote_total_price",
    "availability_30",
    "availability_60",
    "availability_90",
]


def create_storage(spark: SparkSession) -> None:
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
    spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.raw")


# Maps a city folder to its path on Inside Airbnb and its role, training or new
def load_cities() -> dict[str, dict[str, str]]:
    return json.loads(CITIES_FILE.read_text(encoding="utf-8"))


def listings_url(city_path: str, snapshot: str) -> str:
    return f"https://data.insideairbnb.com/{city_path}/{snapshot}/data/listings.csv.gz"


# A blocked or moved download often returns an HTML page instead of the archive
def check_download(path: Path, sha256: str | None = None) -> None:
    with path.open("rb") as file:
        if file.read(2) != b"\x1f\x8b":
            msg = f"{path} is not a gzip file"
            raise ValueError(msg)
        file.seek(0)
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    if sha256 and digest != sha256:
        msg = f"{path} has sha256 {digest}, expected {sha256}"
        raise ValueError(msg)


# The page links the latest snapshot of a city as .../<path>/<YYYY-MM-DD>/data/listings.csv.gz
def latest_listings_url(page: str, city_path: str) -> str:
    pattern = (
        r"https://data\.insideairbnb\.com/"
        + re.escape(city_path)
        + r"/(\d{4}-\d{2}-\d{2})/data/listings\.csv\.gz"
    )
    links = {match.group(1): match.group(0) for match in re.finditer(pattern, page)}
    if not links:
        msg = f"no listings.csv.gz link for {city_path!r} on {LISTINGS_PAGE}"
        raise LookupError(msg)
    return links[max(links)]


def raw_path(city: str) -> str:
    return f"{RAW}/{city}/listings.csv.gz"


def for_snapshot(df: DataFrame, city: str, snapshot: date) -> DataFrame:
    return df.filter((F.col("city") == city) & (F.col("snapshot_date") == F.lit(snapshot)))


def latest_snapshot(spark: SparkSession, table: str, city: str) -> date:
    snapshot = (
        spark.table(table).filter(F.col("city") == city).agg(F.max("snapshot_date")).first()[0]
    )
    if snapshot is None:
        msg = f"{table} has no rows for {city}"
        raise LookupError(msg)
    return snapshot


def replace_snapshot(df: DataFrame, table: str, city: str, snapshot: date) -> None:
    # Re-running a city replaces only its snapshot and never touches other cities
    writer = df.write.format("delta").option("mergeSchema", "true")
    spark = df.sparkSession
    if spark.catalog.tableExists(table):
        condition = f"city = '{city}' AND snapshot_date = DATE'{snapshot.isoformat()}'"
        writer = writer.mode("overwrite").option("replaceWhere", condition)
    else:
        writer = writer.mode("overwrite")
    writer.saveAsTable(table)


def split_valid(df: DataFrame, rules: dict[str, str]) -> tuple[DataFrame, DataFrame]:
    # A rule that evaluates to NULL counts as failed, otherwise the row would land in neither table
    checks = {name: F.coalesce(F.expr(rule), F.lit(False)) for name, rule in rules.items()}
    failed = F.concat_ws(",", *[F.when(~check, F.lit(name)) for name, check in checks.items()])
    tagged = df.withColumn("failed_rules", failed)
    return (
        tagged.filter(F.col("failed_rules") == "").drop("failed_rules"),
        tagged.filter(F.col("failed_rules") != ""),
    )


class RunLog:
    def __init__(
        self, spark: SparkSession, city: str, snapshot: date | None = None, run_id: str = "manual"
    ) -> None:
        self.spark = spark
        self.city = city
        self.snapshot = snapshot
        self.run_id = run_id

    def write(
        self, stage: str, status: str, rows_in: int = 0, rows_out: int = 0, note: str = ""
    ) -> None:
        row = (
            datetime.now(UTC),
            self.run_id,
            self.city,
            self.snapshot,
            stage,
            status,
            rows_in,
            rows_out,
            note,
        )
        schema = (
            "logged_at timestamp, run_id string, city string, snapshot_date date, stage string, "
            "status string, rows_in long, rows_out long, note string"
        )
        self._append([row], schema, RUN_LOG)

    def write_checks(self, results: dict[str, tuple[bool, str]]) -> None:
        now = datetime.now(UTC)
        rows = [
            (now, self.run_id, self.city, self.snapshot, name, passed, detail)
            for name, (passed, detail) in results.items()
        ]
        schema = (
            "checked_at timestamp, run_id string, city string, snapshot_date date, "
            "check string, passed boolean, detail string"
        )
        self._append(rows, schema, QUALITY_CHECKS)

    def _append(self, rows: list[tuple], schema: str, table: str) -> None:
        (
            self.spark.createDataFrame(rows, schema)
            .write.mode("append")
            .option("mergeSchema", "true")
            .saveAsTable(table)
        )

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        # A crash is written to the log first, so a failed run leaves a record of what broke
        try:
            yield
        except Exception as error:
            self.write(name, "failed", note=f"{type(error).__name__}: {error}"[:1000])
            raise


# Great-circle distance between two points given in degrees
def distance_km(lat: Column, lon: Column, lat0: Column, lon0: Column) -> Column:
    a = (
        F.sin(F.radians(lat - lat0) / 2) ** 2
        + F.cos(F.radians(lat)) * F.cos(F.radians(lat0)) * F.sin(F.radians(lon - lon0) / 2) ** 2
    )
    return 2 * 6371.0 * F.asin(F.sqrt(F.least(F.lit(1.0), a)))
