from pyspark.sql import SparkSession

spark = SparkSession.builder \
    .appName("ClickHouseTest") \
    .getOrCreate()

df = spark.read \
    .format("jdbc") \
    .option("driver", "com.clickhouse.jdbc.ClickHouseDriver") \
    .option("url", "jdbc:clickhouse://clickhouse:8123/default?user=default&password=clickhouse_password_123&jdbc_compliance=true") \
    .option("dbtable", "(SELECT 1 AS value) AS t") \
    .option("customSchema", "value INT") \
    .load()

df.show()
spark.stop()
