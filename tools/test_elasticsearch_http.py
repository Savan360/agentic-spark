import requests
import json
from pyspark.sql import SparkSession

spark = SparkSession.builder.appName("ElasticHTTP").getOrCreate()

# Укажите ваш индекс (замените на реальный)
index = "your_index"
url = f"http://elasticsearch:9200/{index}/_search?size=10"

response = requests.get(url)

if response.status_code == 200:
    data = response.json()
    hits = data.get("hits", {}).get("hits", [])
    sources = [hit["_source"] for hit in hits]
    if sources:
        df = spark.createDataFrame(sources)
        df.show()
    else:
        print("No data")
else:
    print(f"Error: {response.status_code} - {response.text}")

spark.stop()
