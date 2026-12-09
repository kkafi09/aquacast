import os

from pyspark.sql import SparkSession

from .config import get_settings


def get_spark(app: str) -> SparkSession:
    s = get_settings()
    tmp = s.data_dir / "_spark_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    builder = (
        SparkSession.builder.appName(app)
        .master(f"local[{s.spark_local_cores}]")
        .config("spark.driver.memory", s.spark_driver_memory)
        .config("spark.sql.shuffle.partitions", str(s.spark_shuffle_partitions))
        .config("spark.sql.adaptive.enabled", "true")
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
        .config("spark.sql.parquet.compression.codec", "zstd")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.ansi.enabled", "false")
        .config("spark.ui.enabled", "false")
        .config("spark.local.dir", str(tmp))
    )
    if os.path.exists(s.pipeline_jdbc_jar):
        builder = builder.config("spark.jars", s.pipeline_jdbc_jar)
    spark = builder.getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark
