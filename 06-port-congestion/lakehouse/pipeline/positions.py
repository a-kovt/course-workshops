from pyspark import pipelines as dp
from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from common import (
    HARD_RULES,
    RAW,
    RAW_SCHEMA,
    SOFT_RULES,
    apply_soft,
    assign_port,
    load_ports,
    typed,
)


@dp.table(comment="Raw AIS positions from the uploaded daily files, every column as text")
def pipeline_bronze_positions() -> DataFrame:
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "csv")
        .option("header", "true")
        .option("pathGlobFilter", "ais-*.csv.gz")
        .schema(RAW_SCHEMA)
        .load(RAW)
        .select("*", F.col("_metadata.file_name").alias("_source_file"))
    )


@dp.table(comment="Typed positions in the port areas that pass every hard rule")
@dp.expect_all_or_drop(HARD_RULES)
def pipeline_silver_positions() -> DataFrame:
    positions = typed(spark.readStream.table("pipeline_bronze_positions"))
    return apply_soft(assign_port(positions, load_ports()), SOFT_RULES)


@dp.materialized_view(comment="Positions and ships per port and day")
def pipeline_port_daily() -> DataFrame:
    return (
        spark.read.table("pipeline_silver_positions")
        .groupBy("port", F.to_date("event_time").alias("date"))
        .agg(F.count("*").alias("positions"), F.countDistinct("mmsi").alias("ships"))
    )
