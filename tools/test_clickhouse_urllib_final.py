import json
import urllib.request
import base64
from pyspark.sql import SparkSession

spark = SparkSession.builder.appName("ClickHouseHTTP").getOrCreate()

query = "SELECT name FROM system.tables LIMIT 10"
user = "default"
password = "clickhouse_password_123"
url = f"http://clickhouse:8123/?query={query}"

# Basic Auth
credentials = f"{user}:{password}"
encoded_credentials = base64.b64encode(credentials.encode()).decode()
headers = {
    "Authorization": f"Basic {encoded_credentials}",
    "X-ClickHouse-Format": "JSONEachRow"
}

req = urllib.request.Request(url, headers=headers)

try:
    with urllib.request.urlopen(req, timeout=30) as response:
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
