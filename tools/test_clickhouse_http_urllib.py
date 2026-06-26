import json
import urllib.request
import urllib.parse
from pyspark.sql import SparkSession

spark = SparkSession.builder \
    .appName("ClickHouseHTTP") \
    .getOrCreate()

# Параметры запроса
query = "SELECT name FROM system.tables LIMIT 10"
params = {
    "query": query,
    "user": "default",
    "password": "clickhouse_password_123",
    "format": "JSONEachRow"
}

url = "http://clickhouse:8123/?" + urllib.parse.urlencode(params)

try:
    with urllib.request.urlopen(url, timeout=30) as response:
        data = response.read().decode('utf-8')
        lines = [line for line in data.strip().split('\n') if line]
        if lines:
            rows = [json.loads(line) for line in lines]
            df = spark.createDataFrame(rows)
            df.show()
        else:
            print("No data returned.")
except Exception as e:
    print(f"Error: {e}")

spark.stop()
