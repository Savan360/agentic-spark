#!/usr/bin/env python3
"""
Standalone synthetic Elasticsearch log generator.

By default generates a regular JSON array:
  [
    {"@timestamp":"...","service":"...","message":"..."}
  ]

It can also generate JSONL or Elasticsearch Bulk NDJSON with --format.

Dependencies: Python 3.9+, standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


SERVICES = [
    {
        "name": "aurora-gateway",
        "host": "edge-01",
        "team": "platform",
        "upstream": "aurora-gateway:8080",
        "paths": ["/api/v1/search", "/api/v1/login", "/api/v1/catalog", "/api/v1/orders"],
        "warning_code": "UPSTREAM_RETRY",
        "warning_message": "upstream retry succeeded after a transient gateway failure",
        "error_code": "UPSTREAM_BAD_RESPONSE",
        "error_message": "upstream returned an invalid response to the gateway",
    },
    {
        "name": "orion-checkout",
        "host": "app-01",
        "team": "commerce",
        "upstream": "orion-checkout:8080",
        "paths": ["/checkout", "/checkout/confirm", "/cart/validate", "/orders/create"],
        "warning_code": "CART_VALIDATION_RETRY",
        "warning_message": "cart validation required a retry before checkout",
        "error_code": "CHECKOUT_STATE_CONFLICT",
        "error_message": "checkout state changed during order confirmation",
    },
    {
        "name": "vega-payments",
        "host": "app-02",
        "team": "payments",
        "upstream": "vega-payments:8080",
        "paths": ["/payments/authorize", "/payments/capture", "/payments/refund", "/payments/status"],
        "warning_code": "PROVIDER_RETRY",
        "warning_message": "payment provider request succeeded after a retry",
        "error_code": "PAYMENT_PROVIDER_REJECTED",
        "error_message": "payment provider rejected the operation",
    },
    {
        "name": "nova-inventory",
        "host": "app-03",
        "team": "supply",
        "upstream": "nova-inventory:8080",
        "paths": ["/inventory/reserve", "/inventory/release", "/inventory/search", "/inventory/sync"],
        "warning_code": "REPLICA_LAG",
        "warning_message": "inventory read replica lag exceeded the warning threshold",
        "error_code": "INVENTORY_VERSION_CONFLICT",
        "error_message": "inventory version conflict during reservation",
    },
    {
        "name": "lumen-notifications",
        "host": "app-04",
        "team": "crm",
        "upstream": "lumen-notifications:8080",
        "paths": ["/notifications/email", "/notifications/sms", "/notifications/push", "/webhooks/provider"],
        "warning_code": "DELIVERY_RETRY",
        "warning_message": "notification delivery succeeded after a provider retry",
        "error_code": "DELIVERY_PROVIDER_ERROR",
        "error_message": "notification provider rejected the delivery request",
    },
]

INCIDENTS = [
    {
        "name": "payment_provider_timeout",
        "service": "vega-payments",
        "start": "2021-03-15T09:10:00Z",
        "end": "2021-03-15T12:40:00Z",
        "status": 504,
        "error_rate": 5,
        "latency_add": 3400,
        "error_code": "PAYMENT_PROVIDER_TIMEOUT",
        "message": "upstream timed out while reading response header from payment provider",
    },
    {
        "name": "notification_queue_backlog",
        "service": "lumen-notifications",
        "start": "2021-11-26T16:30:00Z",
        "end": "2021-11-26T22:20:00Z",
        "status": 429,
        "error_rate": 4,
        "latency_add": 2800,
        "error_code": "QUEUE_BACKLOG",
        "message": "message broker publish timeout, notification queue backlog detected",
    },
    {
        "name": "checkout_connection_pool_exhausted",
        "service": "orion-checkout",
        "start": "2022-02-07T12:20:00Z",
        "end": "2022-02-07T17:05:00Z",
        "status": 503,
        "error_rate": 4,
        "latency_add": 2100,
        "error_code": "CHECKOUT_POOL_EXHAUSTED",
        "message": "connection pool exhausted while connecting to checkout database",
    },
    {
        "name": "inventory_db_lock_contention",
        "service": "nova-inventory",
        "start": "2023-01-24T19:45:00Z",
        "end": "2023-01-25T01:10:00Z",
        "status": 409,
        "error_rate": 6,
        "latency_add": 2300,
        "error_code": "INVENTORY_LOCK_TIMEOUT",
        "message": "database lock wait timeout exceeded during inventory reservation",
    },
    {
        "name": "gateway_tls_handshake_spike",
        "service": "aurora-gateway",
        "start": "2025-12-22T03:00:00Z",
        "end": "2025-12-22T05:20:00Z",
        "status": 525,
        "error_rate": 6,
        "latency_add": 1200,
        "error_code": "TLS_HANDSHAKE_FAILED",
        "message": "SSL_do_handshake() failed while SSL handshaking to upstream",
    },
]

DATA_GAPS = [
    ("2022-05-18T02:00:00Z", "2022-05-18T07:00:00Z"),
    ("2024-01-12T18:00:00Z", "2024-01-13T03:00:00Z"),
    ("2025-09-03T10:00:00Z", "2025-09-03T14:00:00Z"),
]


def parse_dt(value: str) -> datetime:
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def stable_int(seed: int, modulo: int) -> int:
    return (seed * 1103515245 + 12345) % modulo


def interval_context(timestamp: datetime, service_name: str):
    for incident in INCIDENTS:
        if incident["service"] != service_name:
            continue
        start = parse_dt(incident["start"])
        end = parse_dt(incident["end"])
        if start <= timestamp < end:
            return incident, "active"
        if start - timedelta(hours=2) <= timestamp < start:
            return incident, "warning"
        if end <= timestamp < end + timedelta(hours=1):
            return incident, "recovery"
    return None, "normal"


def is_gap(timestamp: datetime) -> bool:
    return any(parse_dt(start) <= timestamp < parse_dt(end) for start, end in DATA_GAPS)


def traffic_weight(timestamp: datetime) -> float:
    if is_gap(timestamp):
        return 0.0
    year_growth = 1.0 + max(0, timestamp.year - 2021) * 0.11
    weekday_weight = 0.72 if timestamp.weekday() >= 5 else 1.0
    if 8 <= timestamp.hour < 12:
        hour_weight = 1.45
    elif 12 <= timestamp.hour < 19:
        hour_weight = 1.25
    elif 19 <= timestamp.hour < 23:
        hour_weight = 0.9
    else:
        hour_weight = 0.38
    month_weight = 1.22 if timestamp.month in (11, 12) else 0.9 if timestamp.month in (1, 2) else 1.0
    return year_growth * weekday_weight * hour_weight * month_weight


def weighted_hours(start: datetime, end: datetime):
    hours = []
    cumulative = []
    total = 0.0
    cursor = start.replace(minute=0, second=0, microsecond=0)
    while cursor < end:
        weight = traffic_weight(cursor)
        if weight > 0:
            hours.append(cursor)
            total += weight
            cumulative.append(total)
        cursor += timedelta(hours=1)
    if not hours:
        raise SystemExit("No available hours in the selected period")
    return hours, cumulative, total


def timestamp_for_fraction(fraction: float, seq: int, hours, cumulative, total_weight: float, end: datetime):
    target = min(max(fraction, 0.0), 0.999999999) * total_weight
    lo, hi = 0, len(cumulative) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if cumulative[mid] < target:
            lo = mid + 1
        else:
            hi = mid
    second = stable_int(seq + 97, 3600)
    return min(hours[lo] + timedelta(seconds=second), end - timedelta(milliseconds=1))


def build_document(seq: int, timestamp: datetime) -> dict:
    service = SERVICES[seq % len(SERVICES)]
    path = service["paths"][(seq // len(SERVICES)) % len(service["paths"])]
    method = ["GET", "POST", "PUT", "DELETE"][stable_int(seq, 4)]
    agent = ["desktop-web", "mobile-ios", "mobile-android", "partner-api", "backoffice"][stable_int(seq + 3, 5)]
    country = ["BY", "PL", "DE", "KZ", "TR", "AE", "JP"][stable_int(seq + 7, 7)]
    worker = ["nginx-edge-a", "nginx-edge-b", "nginx-edge-c"][stable_int(seq + 11, 3)]
    incident, phase = interval_context(timestamp, service["name"])

    upstream_latency = 28 + stable_int(seq + timestamp.minute, 220)
    latency = upstream_latency + stable_int(seq + 13, 80)
    status = 200
    level = "info"
    error_code = ""
    message = "request completed"
    incident_name = "none"

    if stable_int(seq + timestamp.day, 113) == 0:
        level = "warn"
        error_code = service["warning_code"]
        message = service["warning_message"]
        upstream_latency += 180 + stable_int(seq, 420)
        latency = upstream_latency + stable_int(seq + 13, 80)

    if stable_int(seq + timestamp.day, 587) == 0:
        status = 500
        level = "error"
        error_code = service["error_code"]
        message = service["error_message"]
        upstream_latency += 700
        latency = upstream_latency + stable_int(seq + 13, 80)

    if incident and phase == "warning":
        level = "warn"
        error_code = incident["error_code"] + "_EARLY_WARNING"
        message = f"early warning threshold exceeded before {incident['name']}"
        upstream_latency += incident["latency_add"] // 5 + stable_int(seq, 320)
        latency = upstream_latency + stable_int(seq + 13, 80)

    if incident and phase == "active":
        incident_name = incident["name"]
        upstream_latency += incident["latency_add"] + stable_int(seq, 900)
        latency = upstream_latency + stable_int(seq + 13, 80)
        if seq % incident["error_rate"] == 0:
            status = incident["status"]
            level = "error"
            error_code = incident["error_code"]
            message = incident["message"]
        else:
            level = "warn"
            message = f"degraded upstream latency during {incident['name']}"

    if incident and phase == "recovery":
        level = "warn"
        error_code = incident["error_code"] + "_RECOVERY"
        message = f"service recovering after {incident['name']}"
        upstream_latency += incident["latency_add"] // 4 + stable_int(seq, 260)
        latency = upstream_latency + stable_int(seq + 13, 80)

    request_id = f"req-{timestamp.strftime('%Y%m%d%H%M%S')}-{seq:012d}"
    trace_id = f"trc-{timestamp.strftime('%Y%m%d')}-{stable_int(seq, 10_000_000):07d}"

    doc = {
        "@timestamp": iso(timestamp),
        "event": {"dataset": "nginx.access", "kind": "event"},
        "environment": "synthetic-prod",
        "service": service["name"],
        "host": service["host"],
        "level": level,
        "message": message,
        "error_code": error_code,
        "incident": incident_name,
        "release": f"{service['name']}-{timestamp.year}.{int(timestamp.strftime('%U')):02d}.{stable_int(timestamp.isocalendar()[1] + len(service['name']), 17)}",
        "trace_id": trace_id,
        "span_id": f"spn-{stable_int(seq + 41, 1_000_000):06d}",
        "request_id": request_id,
        "user_id": f"user-{100_000 + stable_int(seq + 29, 900_000)}",
        "nginx": {
            "worker": worker,
            "remote_addr": f"10.{stable_int(seq, 240)}.{stable_int(seq + 1, 240)}.{1 + stable_int(seq + 2, 250)}",
            "method": method,
            "path": path,
            "status": status,
            "request_time": round(latency / 1000, 3),
            "upstream_response_time": round(upstream_latency / 1000, 3),
            "upstream_addr": service["upstream"],
            "bytes_sent": 480 + stable_int(seq + 17, 180_000),
            "referer": "https://app.example.local/dashboard",
            "request": f"{method} {path} HTTP/1.1",
        },
        "http": {
            "method": method,
            "path": path,
            "status_code": status,
            "latency_ms": latency,
            "upstream_latency_ms": upstream_latency,
            "user_agent": agent,
        },
        "geo": {"country_iso_code": country},
        "labels": {
            "team": service["team"],
            "source": "standalone-elasticsearch-log-generator",
            "log_flavor": "nginx-plus-app-context",
        },
        "debug": {
            "retry_count": stable_int(seq + 53, 4) if level != "info" else 0,
            "circuit_breaker_open": incident_name != "none" and stable_int(seq + 59, 9) == 0,
            "payload_class": ["small", "medium", "large"][stable_int(seq + 61, 3)],
        },
    }

    if stable_int(seq + 101, 4901) == 0:
        doc.pop("user_id", None)
    if stable_int(seq + 103, 8209) == 0:
        doc["http"].pop("upstream_latency_ms", None)
        doc["nginx"].pop("upstream_response_time", None)
    if stable_int(seq + 107, 1777) == 0:
        doc.pop("geo", None)
    return doc


def index_suffix(timestamp: datetime, granularity: str) -> str:
    if granularity == "daily":
        return timestamp.strftime("%Y.%m.%d")
    if granularity == "yearly":
        return timestamp.strftime("%Y")
    return timestamp.strftime("%Y.%m")


def parse_args():
    parser = argparse.ArgumentParser(description="Generate synthetic JSON logs.")
    parser.add_argument("-o", "--output", required=True, help="Output log file")
    parser.add_argument("--meta-output", help="Metadata JSON output path")
    parser.add_argument(
        "--format",
        choices=("json", "jsonl", "bulk"),
        default="json",
        help="Output format: json=array of log objects, jsonl=one log object per line, bulk=Elasticsearch Bulk NDJSON",
    )
    parser.add_argument("--target-mb", type=int, default=1024, help="Target size in MiB")
    parser.add_argument("--index-prefix", default="nginx-logs")
    parser.add_argument("--index-granularity", choices=("daily", "monthly", "yearly"), default="monthly")
    parser.add_argument("--start", default="2021-01-01T00:00:00Z")
    parser.add_argument("--end", default="2026-06-18T00:00:00Z")
    parser.add_argument("--progress-every-mb", type=int, default=1024, help="Print progress every N MiB; 0 disables")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output = Path(args.output)
    meta_output = Path(args.meta_output) if args.meta_output else output.with_suffix(output.suffix + ".meta.json")
    start = parse_dt(args.start)
    end = parse_dt(args.end)
    if end <= start:
        raise SystemExit("--end must be later than --start")

    output.parent.mkdir(parents=True, exist_ok=True)
    meta_output.parent.mkdir(parents=True, exist_ok=True)

    target_bytes = args.target_mb * 1024 * 1024
    progress_step = args.progress_every_mb * 1024 * 1024 if args.progress_every_mb > 0 else 0
    next_progress = progress_step
    hours, cumulative, total_weight = weighted_hours(start, end)
    counts = {}
    bytes_written = 0
    seq = 0

    with output.open("w", encoding="utf-8") as stream:
        if args.format == "json":
            stream.write("[\n")
            bytes_written += 2

        while bytes_written < target_bytes:
            fraction = bytes_written / max(target_bytes, 1)
            timestamp = timestamp_for_fraction(fraction, seq, hours, cumulative, total_weight, end)
            index_name = f"{args.index_prefix}-{index_suffix(timestamp, args.index_granularity)}"
            doc_id = f"{index_name}-{seq:012d}"
            document_line = json.dumps(build_document(seq, timestamp), ensure_ascii=False, separators=(",", ":"))

            if args.format == "bulk":
                action_line = json.dumps({"index": {"_index": index_name, "_id": doc_id}}, separators=(",", ":"))
                chunk = action_line + "\n" + document_line + "\n"
            elif args.format == "jsonl":
                chunk = document_line + "\n"
            else:
                prefix = "" if seq == 0 else ",\n"
                chunk = prefix + document_line

            stream.write(chunk)
            bytes_written += len(chunk.encode("utf-8"))
            counts[index_name] = counts.get(index_name, 0) + 1
            seq += 1

            if progress_step and bytes_written >= next_progress:
                print(
                    f"[progress] {bytes_written / 1024**3:.2f} GiB, docs={seq:,}",
                    file=sys.stderr,
                    flush=True,
                )
                while next_progress <= bytes_written:
                    next_progress += progress_step

        if args.format == "json":
            stream.write("\n]\n")
            bytes_written += 3

    metadata = {
        "output": str(output),
        "format": args.format,
        "documents": seq,
        "targetMB": args.target_mb,
        "bytes": bytes_written,
        "indexPrefix": args.index_prefix,
        "indexGranularity": args.index_granularity,
        "indexPattern": f"{args.index_prefix}-*",
        "start": iso(start),
        "end": iso(end),
        "services": [service["name"] for service in SERVICES],
        "incidents": [
            {"name": item["name"], "service": item["service"], "start": item["start"], "end": item["end"]}
            for item in INCIDENTS
        ],
        "indices": counts,
    }
    meta_output.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metadata, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
