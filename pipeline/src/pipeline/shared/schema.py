"""skema fleet-monthly-v3 (diturunkan dari fleet-monthly-v3.schema.json)."""

from pyspark.sql import types as T

COLUMNS = [
    ("date", "DATE"),
    ("year", "INTEGER"),
    ("month", "INTEGER"),
    ("cell_ll_lat", "FLOAT"),
    ("cell_ll_lon", "FLOAT"),
    ("flag", "STRING"),
    ("geartype", "STRING"),
    ("hours", "FLOAT"),
    ("fishing_hours", "FLOAT"),
    ("mmsi_present", "INTEGER"),
]
COLUMN_NAMES = [c for c, _ in COLUMNS]

KEY_COLUMNS = ["date", "year", "month", "cell_ll_lat", "cell_ll_lon", "flag", "geartype"]
MEASURE_COLUMNS = ["hours", "fishing_hours", "mmsi_present"]

# induk hierarki geartype gfw; selain yang tercantum, induknya dirinya sendiri
GEARTYPE_PARENT = {
    "seiners": "seiners",
    "purse_seines": "seiners",
    "tuna_purse_seines": "seiners",
    "other_purse_seines": "seiners",
    "other_seines": "seiners",
    "fixed_gear": "fixed_gear",
    "set_gillnets": "fixed_gear",
    "set_longlines": "fixed_gear",
    "pots_and_traps": "fixed_gear",
}

_SPARK_TYPES = {
    "DATE": T.DateType(),
    "INTEGER": T.IntegerType(),
    "FLOAT": T.DoubleType(),
    "STRING": T.StringType(),
}


def spark_schema() -> T.StructType:
    return T.StructType([T.StructField(n, _SPARK_TYPES[t], True) for n, t in COLUMNS])
