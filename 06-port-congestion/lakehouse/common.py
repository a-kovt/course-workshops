import json
from pathlib import Path

from pyspark.ml import Pipeline
from pyspark.ml.feature import OneHotEncoder, StringIndexer, VectorAssembler
from pyspark.ml.regression import GBTRegressor
from pyspark.sql import Column, DataFrame, SparkSession, Window
from pyspark.sql import functions as F

CATALOG = "workspace"
SCHEMA = "congestion"
RAW = f"/Volumes/{CATALOG}/{SCHEMA}/raw"
CHECKPOINTS = f"/Volumes/{CATALOG}/{SCHEMA}/checkpoints"

WORKSHOP = Path(__file__).resolve().parents[1]
PORTS_FILE = WORKSHOP / "ports.json"
ANCHORAGES_FILE = WORKSHOP / "zones" / "anchorages.geojson"


def table(name: str) -> str:
    return f"{CATALOG}.{SCHEMA}.{name}"


BRONZE = table("bronze_positions")
SILVER = table("silver_positions")
QUARANTINE = table("silver_quarantine")
QUALITY = table("quality_report")
ZONE_CELLS = table("zone_cells")
DIM_PORT = table("dim_port")
DIM_VESSEL = table("dim_vessel")
DIM_VESSEL_TYPE = table("dim_vessel_type")
DIM_NAV_STATUS = table("dim_nav_status")
DIM_DATE = table("dim_date")
STAYS = table("fact_stay")
PORT_CALLS = table("fact_port_call")
AT_ANCHOR = table("gold_at_anchor_hourly")
DAILY = table("gold_port_daily")
PREDICTIONS = table("gold_wait_predictions")
MODEL_METRICS = table("gold_wait_model_metrics")

H3_RESOLUTION = 9

RAW_COLUMNS = [
    "mmsi",
    "base_date_time",
    "longitude",
    "latitude",
    "sog",
    "cog",
    "heading",
    "vessel_name",
    "imo",
    "call_sign",
    "vessel_type",
    "status",
    "length",
    "width",
    "draft",
    "cargo",
    "transceiver",
]
RAW_SCHEMA = ", ".join(f"{column} string" for column in RAW_COLUMNS)

COMMERCIAL = "vessel_type BETWEEN 70 AND 89 AND length >= 100"

HARD_RULES = {
    "valid_mmsi": "mmsi RLIKE '^[2-7][0-9]{8}$'",
    "has_time": "event_time IS NOT NULL",
    "valid_position": "latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180",
    "valid_speed": "sog BETWEEN 0 AND 60",
    "in_a_port": "port IS NOT NULL",
}

SOFT_RULES = {
    "cog": "cog >= 0 AND cog < 360",
    "heading": "heading >= 0 AND heading < 360",
    "length": "length BETWEEN 5 AND 500",
    "width": "width BETWEEN 2 AND 80",
    "draft": "draft BETWEEN 0.5 AND 25",
}


VESSEL_GROUPS = [
    (30, 30, "fishing"),
    (31, 32, "towing"),
    (33, 34, "special craft"),
    (35, 35, "military"),
    (36, 37, "pleasure craft"),
    (40, 49, "high speed craft"),
    (50, 59, "service vessel"),
    (60, 69, "passenger"),
    (70, 79, "cargo"),
    (80, 89, "tanker"),
    (90, 99, "other"),
]

NAV_STATUS = {
    0: "under way using engine",
    1: "at anchor",
    2: "not under command",
    3: "restricted manoeuvrability",
    4: "constrained by draught",
    5: "moored",
    6: "aground",
    7: "engaged in fishing",
    8: "under way sailing",
    15: "not defined",
}


def vessel_group(code: Column) -> Column:
    group = F.lit("unknown")
    for low, high, name in reversed(VESSEL_GROUPS):
        group = F.when(code.between(low, high), F.lit(name)).otherwise(group)
    return group


def checkpoint(name: str) -> str:
    return f"{CHECKPOINTS}/{name}"


def load_ports() -> dict[str, dict]:
    return json.loads(PORTS_FILE.read_text(encoding="utf-8"))


def create_storage(spark: SparkSession) -> None:
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
    spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.raw")
    spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.checkpoints")


def typed(bronze: DataFrame) -> DataFrame:
    def number(name: str, kind: str = "double") -> Column:
        return F.expr(f"try_cast({name} AS {kind})").alias(name)

    return bronze.select(
        F.trim("mmsi").alias("mmsi"),
        F.expr("try_cast(base_date_time AS timestamp)").alias("event_time"),
        number("longitude"),
        number("latitude"),
        number("sog"),
        number("cog"),
        number("heading"),
        F.trim("vessel_name").alias("vessel_name"),
        F.trim("imo").alias("imo"),
        number("vessel_type", "int"),
        number("status", "int"),
        number("length"),
        number("width"),
        number("draft"),
        "_source_file",
    )


def assign_port(positions: DataFrame, ports: dict[str, dict]) -> DataFrame:
    port = F.lit(None).cast("string")
    for code, settings in reversed(ports.items()):
        west, south, east, north = settings["bbox"]
        inside = F.col("longitude").between(west, east) & F.col("latitude").between(south, north)
        port = F.when(inside, F.lit(code)).otherwise(port)
    return positions.withColumn("port", port)


def split_hard(positions: DataFrame, rules: dict[str, str]) -> tuple[DataFrame, DataFrame]:
    checks = {name: F.coalesce(F.expr(rule), F.lit(False)) for name, rule in rules.items()}
    reason = F.concat_ws(",", *[F.when(~check, F.lit(name)) for name, check in checks.items()])
    tagged = positions.withColumn("reject_reason", reason)
    return (
        tagged.filter(F.col("reject_reason") == "").drop("reject_reason"),
        tagged.filter(F.col("reject_reason") != ""),
    )


def apply_soft(positions: DataFrame, rules: dict[str, str]) -> DataFrame:
    broken = {column: F.col(column).isNotNull() & ~F.expr(rule) for column, rule in rules.items()}
    flags = F.filter(
        F.array(*[F.when(check, F.lit(column)) for column, check in broken.items()]),
        lambda flag: flag.isNotNull(),
    )
    cleaned = positions.withColumn("dq_flags", flags)
    for column, check in broken.items():
        cleaned = cleaned.withColumn(column, F.when(~check, F.col(column)))
    return cleaned


def _km(lat1: Column, lon1: Column, lat2: Column, lon2: Column) -> Column:
    a = (
        F.sin(F.radians(lat2 - lat1) / 2) ** 2
        + F.cos(F.radians(lat1)) * F.cos(F.radians(lat2)) * F.sin(F.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * 6371.0 * F.asin(F.sqrt(F.least(F.lit(1.0), a)))


def flag_jumps(positions: DataFrame, max_knots: float = 50, min_km: float = 1.0) -> DataFrame:
    track = Window.partitionBy("mmsi").orderBy("event_time")

    def leg_is_jump(direction: str) -> Column:
        shift = F.lag if direction == "previous" else F.lead
        lat, lon = shift("latitude").over(track), shift("longitude").over(track)
        seconds = F.abs(
            F.unix_timestamp("event_time") - F.unix_timestamp(shift("event_time").over(track))
        )
        km = _km(F.col("latitude"), F.col("longitude"), lat, lon)
        knots = km / 1.852 / F.greatest(seconds, F.lit(1)) * 3600
        return F.coalesce((km > min_km) & (knots > max_knots), F.lit(False))

    return positions.withColumn("is_jump", leg_is_jump("previous") & leg_is_jump("next"))


def state_of(zone_kind: Column, sog: Column) -> Column:
    stopped = sog < 1
    return (
        F.when(stopped & (zone_kind == "anchorage"), "anchorage")
        .when(stopped & (zone_kind == "berth"), "berth")
        .otherwise("moving")
    )


def stays(positions: DataFrame, max_gap_minutes: int = 120) -> DataFrame:
    track = Window.partitionBy("mmsi").orderBy("event_time")
    gap = F.unix_timestamp("event_time") - F.unix_timestamp(F.lag("event_time").over(track))
    changed = (
        (F.col("state") != F.lag("state").over(track))
        | (F.col("port") != F.lag("port").over(track))
        | (gap > max_gap_minutes * 60)
    )
    numbered = positions.withColumn(
        "stay", F.sum(F.coalesce(changed, F.lit(True)).cast("int")).over(track)
    )
    return (
        numbered.filter(F.col("state") != "moving")
        .groupBy("mmsi", "port", "stay", "state")
        .agg(
            F.min("event_time").alias("start_time"),
            F.max("event_time").alias("end_time"),
            F.count("*").alias("positions"),
            F.first("zone_name", ignorenulls=True).alias("zone_name"),
        )
        .withColumn("hours", (F.unix_timestamp("end_time") - F.unix_timestamp("start_time")) / 3600)
    )


def port_calls(
    stays_table: DataFrame, min_hours: float = 1, max_link_hours: float = 48
) -> DataFrame:
    order = Window.partitionBy("mmsi", "port").orderBy("start_time")
    is_berth = (F.col("state") == "berth").cast("int")
    grouped = (
        stays_table.filter(F.col("hours") >= min_hours)
        .withColumn("berths_so_far", F.sum(is_berth).over(order))
        .withColumn("call", F.col("berths_so_far") + F.lit(1) - is_berth)
    )

    anchorage = F.col("state") == "anchorage"
    berth = F.col("state") == "berth"
    calls = (
        grouped.groupBy("mmsi", "port", "call")
        .agg(
            F.min(F.when(anchorage, F.col("start_time"))).alias("anchorage_start"),
            F.max(F.when(anchorage, F.col("end_time"))).alias("anchorage_end"),
            F.min(F.when(berth, F.col("start_time"))).alias("berth_time"),
            F.max(F.when(berth, F.col("hours"))).alias("berth_hours"),
            F.first(F.when(anchorage, F.col("zone_name")), ignorenulls=True).alias("anchorage"),
        )
        .filter(F.col("berth_time").isNotNull())
    )

    link_hours = (F.unix_timestamp("berth_time") - F.unix_timestamp("anchorage_end")) / 3600
    waited = F.col("anchorage_start").isNotNull() & (link_hours <= max_link_hours)
    arrival = F.when(waited, F.col("anchorage_start")).otherwise(F.col("berth_time"))
    return (
        calls.withColumn("waited", waited)
        .withColumn("arrival_time", arrival)
        .withColumn(
            "wait_hours",
            (F.unix_timestamp("berth_time") - F.unix_timestamp("arrival_time")) / 3600,
        )
        .select(
            "mmsi",
            "port",
            "arrival_time",
            "berth_time",
            "wait_hours",
            "waited",
            "berth_hours",
            F.when(F.col("waited"), F.col("anchorage")).alias("anchorage"),
        )
    )


def at_anchor_hourly(stays_table: DataFrame) -> DataFrame:
    hours = F.sequence(
        F.date_trunc("hour", "start_time"),
        F.date_trunc("hour", "end_time"),
        F.expr("INTERVAL 1 HOUR"),
    )
    return (
        stays_table.filter(F.col("state") == "anchorage")
        .select("port", "mmsi", F.explode(hours).alias("hour"))
        .groupBy("port", "hour")
        .agg(F.countDistinct("mmsi").alias("ships_at_anchor"))
    )


CATEGORY_FEATURES = ["port", "vessel_group"]
NUMBER_FEATURES = [
    "length",
    "draft",
    "arrival_hour",
    "arrival_weekday",
    "ships_at_anchor",
    "recent_median_wait",
]


def wait_model() -> Pipeline:
    indexed = [f"{column}_index" for column in CATEGORY_FEATURES]
    encoded = [f"{column}_vector" for column in CATEGORY_FEATURES]
    return Pipeline(
        stages=[
            StringIndexer(inputCols=CATEGORY_FEATURES, outputCols=indexed, handleInvalid="keep"),
            OneHotEncoder(inputCols=indexed, outputCols=encoded, handleInvalid="keep"),
            VectorAssembler(
                inputCols=[*encoded, *NUMBER_FEATURES], outputCol="features", handleInvalid="keep"
            ),
            GBTRegressor(labelCol="label", maxIter=60, maxDepth=4, seed=7),
        ]
    )
