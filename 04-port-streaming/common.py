from dataclasses import dataclass
from datetime import UTC, datetime

from pyspark.sql import Column, DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.streaming import StreamingQuery

CATALOG = "workspace"
SCHEMA = "ports"

LANDING = f"/Volumes/{CATALOG}/{SCHEMA}/landing"
CHECKPOINTS = f"/Volumes/{CATALOG}/{SCHEMA}/checkpoints"

PORTS = f"{CATALOG}.{SCHEMA}.ports"
TRUTH = f"{CATALOG}.{SCHEMA}.truth_visits"
BRONZE = f"{CATALOG}.{SCHEMA}.bronze_positions"
SILVER = f"{CATALOG}.{SCHEMA}.silver_port_positions"
OCCUPANCY = f"{CATALOG}.{SCHEMA}.gold_port_occupancy"
WAITS = f"{CATALOG}.{SCHEMA}.gold_anchorage_waits"

EVENT_SCHEMA = (
    "vessel_id string, event_time timestamp, latitude double, longitude double, speed_knots double"
)
WATERMARK = "2 hours"
FEED_START = datetime(2026, 3, 2, tzinfo=UTC)


@dataclass(frozen=True)
class Port:
    name: str
    berth: tuple[float, float]
    anchorage: tuple[float, float]
    sea_bearing: float
    berths: int
    arrivals_per_day: float


# Approximate coordinates, enough to place synthetic vessels
PORT_LIST = [
    Port("Rotterdam", (51.95, 4.05), (52.05, 3.80), 290, 8, 8.5),
    Port("Hamburg", (53.54, 9.93), (53.90, 8.65), 300, 6, 6.0),
    Port("Gdansk", (54.40, 18.68), (54.50, 18.85), 20, 5, 5.0),
    Port("Constanta", (44.17, 28.66), (44.12, 28.82), 110, 4, 4.2),
]
BERTH_RADIUS_KM = 2.0
ANCHORAGE_RADIUS_KM = 4.0


def create_storage(spark: SparkSession) -> None:
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
    spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.landing")
    spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.checkpoints")


def checkpoint(name: str) -> str:
    return f"{CHECKPOINTS}/{name}"


def run_to_end(query: StreamingQuery) -> list[dict]:
    query.awaitTermination()
    progress = query.recentProgress
    rows = sum(p["numInputRows"] for p in progress)
    print(f"{query.name}: {len(progress)} micro-batches, {rows:,} input rows")
    return progress


# Great-circle distance between two points given in degrees
def distance_km(lat: Column, lon: Column, lat0: Column, lon0: Column) -> Column:
    a = (
        F.sin(F.radians(lat - lat0) / 2) ** 2
        + F.cos(F.radians(lat)) * F.cos(F.radians(lat0)) * F.sin(F.radians(lon - lon0) / 2) ** 2
    )
    return 2 * 6371.0 * F.asin(F.sqrt(F.least(F.lit(1.0), a)))


# Pairs every position with every port and keeps the ones at a berth or at an anchorage
def locate(positions: DataFrame, ports: DataFrame) -> DataFrame:
    lat, lon = F.col("latitude"), F.col("longitude")
    stopped = F.col("speed_knots") < 1
    to_berth = distance_km(lat, lon, F.col("berth_lat"), F.col("berth_lon"))
    to_anchorage = distance_km(lat, lon, F.col("anchorage_lat"), F.col("anchorage_lon"))

    zone = F.when(stopped & (to_berth < BERTH_RADIUS_KM), "berth").when(
        stopped & (to_anchorage < ANCHORAGE_RADIUS_KM), "anchorage"
    )

    return (
        positions.crossJoin(ports)
        .withColumn("zone", zone)
        .filter(F.col("zone").isNotNull())
        .select("port", "zone", "vessel_id", "event_time", "latitude", "longitude", "speed_knots")
    )
