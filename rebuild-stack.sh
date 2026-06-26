#!/bin/bash

echo "========================================="
echo "  🔄 REBUILDING AGENTIC DATA STACK"
echo "========================================="
echo ""

# 1. Останавливаем все контейнеры
echo "📌 Stopping all containers..."
docker compose down

# 2. Удаляем все контейнеры (опционально - чистая пересборка)
echo "📌 Removing all containers..."
docker compose rm -f

# 3. Проверяем и создаем необходимые директории
echo "📌 Creating directories..."
mkdir -p spark-data/logs
mkdir -p grafana/provisioning/datasources
mkdir -p prometheus

# 4. Создаем Spark History Server конфиг
echo "📌 Creating Spark History Server config..."
cat > spark-data/log4j.properties << 'PROP'
log4j.rootCategory=INFO, console
log4j.appender.console=org.apache.log4j.ConsoleAppender
log4j.appender.console.target=System.err
log4j.appender.console.layout=org.apache.log4j.PatternLayout
log4j.appender.console.layout.ConversionPattern=%d{yy/MM/dd HH:mm:ss} %p %c{1}: %m%n
PROP

# 5. Проверяем .env файл
echo "📌 Checking .env file..."
if [ ! -f .env ]; then
    echo "❌ .env file not found! Please create it first."
    exit 1
fi

# Проверяем важные переменные
echo "📌 Verifying critical environment variables:"
grep -q "CLICKHOUSE_PASSWORD" .env && echo "  ✅ CLICKHOUSE_PASSWORD set" || echo "  ❌ CLICKHOUSE_PASSWORD missing"
grep -q "CLICKHOUSE_CLUSTER_ENABLED=false" .env || echo "CLICKHOUSE_CLUSTER_ENABLED=false" >> .env
grep -q "CLICKHOUSE_SKIP_MIGRATIONS=true" .env || echo "CLICKHOUSE_SKIP_MIGRATIONS=true" >> .env

# 6. Запускаем стек
echo ""
echo "🚀 Starting the stack..."
docker compose up -d

# 7. Ждем инициализации
echo "⏳ Waiting for services to initialize (30 seconds)..."
sleep 30

# 8. Проверяем статус
echo ""
echo "========================================="
echo "  📊 SERVICES STATUS"
echo "========================================="
docker compose ps

# 9. Проверяем доступность
echo ""
echo "========================================="
echo "  🔍 SERVICE HEALTH CHECK"
echo "========================================="
curl -s -o /dev/null -w "Langfuse (3000):       %{http_code}\n" http://localhost:3000
curl -s -o /dev/null -w "Grafana (3002):         %{http_code}\n" http://localhost:3002
curl -s -o /dev/null -w "LibreChat (3080):       %{http_code}\n" http://localhost:3080
curl -s -o /dev/null -w "Admin Panel (3081):     %{http_code}\n" http://localhost:3081
curl -s -o /dev/null -w "RAG API (8001):         %{http_code}\n" http://localhost:8001/health 2>/dev/null || echo "RAG API (8001):         N/A"
curl -s -o /dev/null -w "Spark History (18080):  %{http_code}\n" http://localhost:18080
curl -s -o /dev/null -w "ClickHouse (8123):      %{http_code}\n" http://localhost:8123/ping
curl -s -o /dev/null -w "MinIO (9092):           %{http_code}\n" http://localhost:9092/minio/health/ready 2>/dev/null || echo "MinIO (9092):           N/A"

# 10. Проверяем проблемные контейнеры
echo ""
echo "========================================="
echo "  📋 PROBLEMATIC CONTAINERS LOGS"
echo "========================================="

echo ""
echo "=== ClickHouse MCP (unhealthy is OK) ==="
docker logs clickhouse-mcp --tail=5 2>/dev/null || echo "Container not running"

echo ""
echo "=== Spark History Server ==="
docker logs spark-history-server --tail=5 2>/dev/null || echo "Container not running"

# 11. Итог
echo ""
echo "========================================="
echo "  ✅ REBUILD COMPLETE!"
echo "========================================="
echo ""
echo "🔗 ACCESS URLs:"
echo "  🌐 Langfuse:     http://localhost:3000"
echo "  📊 Grafana:      http://localhost:3002"
echo "  💬 LibreChat:    http://localhost:3080"
echo "  ⚙️  Admin Panel:  http://localhost:3081"
echo "  🔗 Spark History: http://localhost:18080"
echo "  🗄️  MinIO:        http://localhost:9093"
echo "  📈 Prometheus:   http://localhost:9090"
echo "  🔍 Elasticsearch: http://localhost:9200"
echo ""
echo "📝 Default credentials:"
echo "  Langfuse: admin@admin.com / password"
echo "  LibreChat: admin@admin.com / password"
echo "  Grafana: admin / admin123"
echo "  MinIO: minio / hBLfukEGFK46upphFp5vpSedJuSk2fmm"
echo "========================================="
