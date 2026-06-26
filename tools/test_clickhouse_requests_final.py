import requests
import json
from pyspark.sql import SparkSession

spark = SparkSession.builder.appName("ClickHouseHTTP").getOrCreate()

url = "http://clickhouse:8123/"
params = {
    "query": "SELECT name FROM system.tables LIMIT 10"
}
headers = {
    "X-ClickHouse-Format": "JSONEachRow"
}
auth = ("default", "clickhouse_password_123")

response = requests.get(url, params=params, headers=headers, auth=auth)

if response.status_code == 200:
    lines = response.text.strip().split('\n')
    data = [json.loads(line) for line in lines if line]
    if data:
        df = spark.createDataFrame(data)
        df.show()
    else:
        print("No data")
else:
    print(f"Error: {response.status_code} - {response.text}")

spark.stop()
