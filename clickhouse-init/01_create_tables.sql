-- Создание таблицы для логов
CREATE TABLE IF NOT EXISTS default.transaction_logs (
    timestamp DateTime,
    service String,
    transaction_id String,
    user_id String,
    status String,
    error_code String,
    error_message String,
    duration_ms UInt32,
    source_ip String,
    user_agent String,
    region String
) ENGINE = MergeTree()
ORDER BY (timestamp, service);

-- Создание материализованного представления для ежедневной статистики
CREATE MATERIALIZED VIEW IF NOT EXISTS default.daily_stats
ENGINE = SummingMergeTree()
ORDER BY (date, service, status)
AS SELECT
    toDate(timestamp) AS date,
    service,
    status,
    count() AS total,
    avg(duration_ms) AS avg_duration
FROM default.transaction_logs
GROUP BY date, service, status;
