import json
import gzip
from elasticsearch import Elasticsearch, helpers

es = Elasticsearch([{"host": "elasticsearch", "port": 9200, "scheme": "http"}])
index_name = "test-logs"

# Создаём индекс с маппингом
es.indices.create(
    index=index_name,
    body={
        "settings": {"number_of_shards": 2, "number_of_replicas": 1},
        "mappings": {
            "properties": {
                "@timestamp": {"type": "date"},
                "level": {"type": "keyword"},
                "service": {"type": "keyword"},
                "user_id": {"type": "keyword"},
                "ip": {"type": "ip"},
                "message": {"type": "text"},
                "duration_ms": {"type": "integer"},
                "status_code": {"type": "integer"}
            }
        }
    },
    ignore=400
)

def generator():
    with gzip.open("/tmp/logs.ndjson.gz", "rt", encoding="utf-8") as f:
        for line in f:
            doc = json.loads(line)
            yield {
                "_index": index_name,
                "_source": doc
            }

success, failed = helpers.bulk(es, generator(), chunk_size=5000, request_timeout=60)
print(f"Success: {success}, Failed: {failed}")
