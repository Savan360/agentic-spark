from pyspark.sql import SparkSession

spark = SparkSession.builder \
    .appName("ClickHouseTableProvider") \
    .getOrCreate()

df = spark.read \
    .format("clickhouse") \
    .option("host", "clickhouse") \
    .option("port", "8123") \
    .option("user", "default") \
    .option("password", "clickhouse_password_123") \
    .option("database", "default") \
    .option("table", "system.tables") \
    .load()

df.show(10)
spark.stop()
