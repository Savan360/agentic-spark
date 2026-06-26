import requests
from pyspark.sql import SparkSession

# Настройки ClickHouse
CH_HOST = "clickhouse"
CH_PORT = "8123"
CH_USER = "default"
CH_PASSWORD = "clickhouse_password_123"
CH_DATABASE = "default"

spark = SparkSession.builder \
    .appName("ClickHouseHTTP") \
    .getOrCreate()

# 1. Выполняем запрос через HTTP API
url = f"http://{CH_HOST}:{CH_PORT}/"
params = {
    "database": CH_DATABASE,
    "query": "SELECT name FROM system.tables LIMIT 10",
    "user": CH_USER,
    "password": CH_PASSWORD,
    "format": "JSONEachRow"
}

response = requests.get(url, params=params, auth=(CH_USER, CH_PASSWORD), timeout=30)

if response.status_code == 200:
    # 2. Преобразуем JSON в Spark DataFrame
    import json
    data = [json.loads(line) for line in response.text.strip().split('\n') if line]
    df = spark.createDataFrame(data)
    df.show()
else:
    print(f"Error: {response.status_code} - {response.text}")

spark.stop()
