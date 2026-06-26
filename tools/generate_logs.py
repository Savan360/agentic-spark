#!/usr/bin/env python3
import json
import random
import time
import uuid
from datetime import datetime, timedelta
from faker import Faker
from elasticsearch import Elasticsearch, helpers
import argparse
import threading
from queue import Queue
import sys

try:
    from tqdm import tqdm
    HAS_TQDM = True
except ImportError:
    HAS_TQDM = False

fake = Faker()
Faker.seed(42)

SERVICES = ['auth', 'payment', 'inventory', 'notification', 'order', 'shipping']
REGIONS = ['us-east', 'eu-west', 'ap-south', 'sa-east']
ERROR_CODES = {
    'TIMEOUT': 'Request timeout',
    'DB_ERROR': 'Database connection error',
    'AUTH_FAIL': 'Authentication failed',
    'VALIDATION': 'Validation error',
    'RATE_LIMIT': 'Rate limit exceeded',
    'SERVICE_UNAVAILABLE': 'Service temporarily unavailable',
    'PAYMENT_DECLINED': 'Payment declined',
    'INVENTORY_LOW': 'Insufficient inventory'
}

def generate_log_entry(start_date, end_date):
    timestamp = fake.date_time_between(start_date=start_date, end_date=end_date)
    service = random.choice(SERVICES)
    transaction_id = str(uuid.uuid4())
    user_id = fake.uuid4()
    status = random.choices(['success', 'failure'], weights=[0.85, 0.15])[0]
    
    duration_ms = random.randint(10, 5000)
    error_code = None
    error_message = None
    if status == 'failure':
        error_code = random.choice(list(ERROR_CODES.keys()))
        error_message = ERROR_CODES[error_code]
    
    return {
        'timestamp': timestamp.isoformat(),
        'service': service,
        'transaction_id': transaction_id,
        'user_id': user_id,
        'status': status,
        'error_code': error_code,
        'error_message': error_message,
        'duration_ms': duration_ms,
        'source_ip': fake.ipv4(),
        'user_agent': fake.user_agent(),
        'region': random.choice(REGIONS)
    }

def generate_batch(batch_size, start_date, end_date):
    for _ in range(batch_size):
        yield generate_log_entry(start_date, end_date)

def index_batch(es, index_name, batch, chunk_size=500):
    actions = []
    for entry in batch:
        actions.append({'_index': index_name, '_source': entry})
    for i in range(0, len(actions), chunk_size):
        chunk = actions[i:i+chunk_size]
        try:
            success, failed = helpers.bulk(es, chunk, stats_only=True, raise_on_error=False)
            if failed:
                print(f"Failed to index {failed} documents")
        except Exception as e:
            print(f"Bulk error: {e}")

def worker(es, index_name, queue, start_date, end_date, batch_size, progress=None):
    while True:
        batch_num = queue.get()
        if batch_num is None:
            break
        batch = list(generate_batch(batch_size, start_date, end_date))
        index_batch(es, index_name, batch)
        queue.task_done()
        if progress:
            progress.update(1)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--start-date', default='2020-01-01')
    parser.add_argument('--end-date', default='2025-01-01')
    parser.add_argument('--index', default='transaction-logs')
    parser.add_argument('--batch-size', type=int, default=1000)
    parser.add_argument('--total-docs', type=int, default=33000000)
    parser.add_argument('--threads', type=int, default=8)
    parser.add_argument('--es-host', default='localhost')
    parser.add_argument('--es-port', type=int, default=9200)
    args = parser.parse_args()

    es = Elasticsearch([{'host': args.es_host, 'port': args.es_port, 'scheme': 'http'}])
    if not es.ping():
        print("Cannot connect to Elasticsearch")
        sys.exit(1)

    settings = {
        'index': {
            'refresh_interval': '30s',
            'number_of_shards': 2,
            'number_of_replicas': 0
        }
    }
    es.indices.create(index=args.index, settings=settings, ignore=400)

    print(f"Generating {args.total_docs} docs into {args.index} using {args.threads} threads")

    start_date = datetime.strptime(args.start_date, '%Y-%m-%d')
    end_date = datetime.strptime(args.end_date, '%Y-%m-%d')

    total_batches = args.total_docs // args.batch_size + 1
    queue = Queue()
    for i in range(total_batches):
        queue.put(i)

    progress = None
    if HAS_TQDM:
        progress = tqdm(total=total_batches, desc="Batches")

    threads = []
    for _ in range(args.threads):
        t = threading.Thread(target=worker, args=(es, args.index, queue, start_date, end_date, args.batch_size, progress))
        t.start()
        threads.append(t)

    queue.join()
    for _ in range(args.threads):
        queue.put(None)
    for t in threads:
        t.join()

    if progress:
        progress.close()

    es.indices.put_settings(index=args.index, body={'index': {'refresh_interval': '1s'}})
    print("Done!")

if __name__ == '__main__':
    main()
