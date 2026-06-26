#!/bin/bash

# Загружаем переменные из .env
if [ -f .env ]; then
    export $(grep -v '^#' .env | xargs)
fi

GRAFANA_URL="${GRAFANA_URL:-http://localhost:3002}"
GRAFANA_ADMIN_USER="${GF_SECURITY_ADMIN_USER:-admin}"
GRAFANA_ADMIN_PASS="${GF_SECURITY_ADMIN_PASSWORD:-admin123}"
SERVICE_ACCOUNT_NAME="mcp-agent"
TOKEN_NAME="mcp-token"

# 1. Создаём Service Account
echo "Creating Service Account..."
RESPONSE=$(curl -s -X POST "${GRAFANA_URL}/api/serviceaccounts" \
  -H "Content-Type: application/json" \
  -u "${GRAFANA_ADMIN_USER}:${GRAFANA_ADMIN_PASS}" \
  -d "{\"name\":\"${SERVICE_ACCOUNT_NAME}\", \"role\":\"Editor\"}")

# Извлекаем ID созданного аккаунта
ACCOUNT_ID=$(echo "$RESPONSE" | jq -r '.id')
if [ "$ACCOUNT_ID" == "null" ] || [ -z "$ACCOUNT_ID" ]; then
  echo "Failed to create Service Account. Response: $RESPONSE"
  exit 1
fi
echo "Service Account created with ID: $ACCOUNT_ID"

# 2. Создаём токен для этого аккаунта
echo "Creating Token..."
TOKEN_RESPONSE=$(curl -s -X POST "${GRAFANA_URL}/api/serviceaccounts/${ACCOUNT_ID}/tokens" \
  -H "Content-Type: application/json" \
  -u "${GRAFANA_ADMIN_USER}:${GRAFANA_ADMIN_PASS}" \
  -d "{\"name\":\"${TOKEN_NAME}\"}")

# Извлекаем сам токен
TOKEN=$(echo "$TOKEN_RESPONSE" | jq -r '.key')
if [ "$TOKEN" == "null" ] || [ -z "$TOKEN" ]; then
  echo "Failed to create Token. Response: $TOKEN_RESPONSE"
  exit 1
fi

echo "Token created successfully:"
echo "GRAFANA_SERVICE_ACCOUNT_TOKEN=$TOKEN"

# 3. Сохраняем токен в .env (перезаписываем или добавляем)
if grep -q "GRAFANA_SERVICE_ACCOUNT_TOKEN" .env; then
  sed -i "s/^GRAFANA_SERVICE_ACCOUNT_TOKEN=.*/GRAFANA_SERVICE_ACCOUNT_TOKEN=$TOKEN/" .env
else
  echo "GRAFANA_SERVICE_ACCOUNT_TOKEN=$TOKEN" >> .env
fi

echo "Token saved to .env"
