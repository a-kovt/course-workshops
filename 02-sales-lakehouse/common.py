from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from pyspark.sql import Column, DataFrame, SparkSession
from pyspark.sql import functions as F

SOURCE = "samples.tpch"
CATALOG = "workspace"
SCHEMA = "sales"
TABLES = ["region", "nation", "supplier", "customer", "part", "partsupp", "orders", "lineitem"]
QUARANTINE = f"{CATALOG}.{SCHEMA}.quarantine"


def net_revenue() -> Column:
    return F.col("l_extendedprice") * (1 - F.col("l_discount"))


def source(table: str) -> str:
    return f"{SOURCE}.{table}"


def bronze(table: str) -> str:
    return f"{CATALOG}.{SCHEMA}.bronze_{table}"


def silver(table: str) -> str:
    return f"{CATALOG}.{SCHEMA}.silver_{table}"


def gold(table: str) -> str:
    return f"{CATALOG}.{SCHEMA}.gold_{table}"


def create_schema(spark: SparkSession) -> None:
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")


def new_batch_id() -> str:
    return f"{datetime.now(UTC):%Y%m%dT%H%M%S}-{uuid4().hex[:8]}"


def money_total(df: DataFrame, amount: Column) -> Decimal:
    return df.agg(F.sum(amount.cast("decimal(38,6)"))).first()[0] or Decimal(0)


def split_valid(df: DataFrame, rules: dict[str, str]) -> tuple[DataFrame, DataFrame]:
    # A rule that evaluates to NULL counts as failed, otherwise the row would land in neither table
    checks = {name: F.coalesce(F.expr(rule), F.lit(False)) for name, rule in rules.items()}
    failed = F.concat_ws(",", *[F.when(~check, F.lit(name)) for name, check in checks.items()])
    tagged = df.withColumn("_failed_rules", failed)
    return (
        tagged.filter(F.col("_failed_rules") == "").drop("_failed_rules"),
        tagged.filter(F.col("_failed_rules") != ""),
    )


def to_quarantine(bad: DataFrame, table: str) -> DataFrame:
    data_columns = [c for c in bad.columns if not c.startswith("_")]
    return bad.select(
        F.lit(table).alias("source_table"),
        F.col("_failed_rules").alias("failed_rules"),
        F.to_json(F.struct(*data_columns)).alias("row_json"),
        F.current_timestamp().alias("quarantined_at"),
    )


def with_parent(df: DataFrame, parent: DataFrame, keys: list[str], flag: str) -> DataFrame:
    parent_keys = parent.select(*keys).distinct().withColumn(flag, F.lit(True))
    return df.join(parent_keys, keys, "left").fillna({flag: False})


def create_table(
    spark: SparkSession,
    name: str,
    df: DataFrame,
    primary_key: list[str],
    checks: dict[str, str],
) -> None:
    columns = ", ".join(
        f"{field.name} {field.dataType.simpleString()}"
        + ("" if field.name.endswith("comment") else " NOT NULL")
        for field in df.schema.fields
    )
    spark.sql(f"DROP TABLE IF EXISTS {name}")
    spark.sql(f"CREATE TABLE {name} ({columns}, PRIMARY KEY ({', '.join(primary_key)}))")
    for constraint, condition in checks.items():
        spark.sql(f"ALTER TABLE {name} ADD CONSTRAINT {constraint} CHECK ({condition})")
    df.write.mode("append").saveAsTable(name)
