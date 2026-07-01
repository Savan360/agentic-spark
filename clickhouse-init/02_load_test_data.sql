INSERT INTO default.transaction_logs
SELECT
    toDateTime('2020-01-01 00:00:00') + rand() % 157784760 AS timestamp,
    ['auth','payment','inventory','notification','order','shipping'][rand() % 6 + 1] AS service,
    generateUUIDv4() AS transaction_id,
    generateUUIDv4() AS user_id,
    ['success','failure'][rand() % 2 + 1] AS status,
    if(status = 'failure', ['TIMEOUT','DB_ERROR','AUTH_FAIL','VALIDATION','RATE_LIMIT','SERVICE_UNAVAILABLE'][rand() % 6 + 1], '') AS error_code,
    if(status = 'failure', error_code, '') AS error_message,
    rand() % 5000 AS duration_ms,
    concat(toString(rand() % 255 + 1), '.', toString(rand() % 255), '.', toString(rand() % 255), '.', toString(rand() % 255)) AS source_ip,
    'Mozilla/5.0' AS user_agent,
    ['us-east','eu-west','ap-south','sa-east'][rand() % 4 + 1] AS region
FROM numbers(10000);
