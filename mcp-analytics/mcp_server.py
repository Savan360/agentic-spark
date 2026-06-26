import subprocess
import time
from mcp.server.fastmcp import FastMCP

# Добавляем json_response=True для совместимости с заголовками Accept
mcp = FastMCP(
    "SparkAnalytics",
    streamable_http_path="/",
    stateless_http=True,
    json_response=True,  # <-- ЭТО НОВЫЙ ПАРАМЕТР
    transport_security={
        "allowed_hosts": ["*"],
        "allowed_origins": ["*"],
        "enable_dns_rebinding_protection": False
    }
)

@mcp.tool()
def run_analytics(start_date: str = "2020-01-01", end_date: str = "2024-12-31", index: str = "transaction-logs") -> str:
    cmd = [
        "docker", "exec", "spark-master",
        "/opt/spark/bin/spark-submit",
        "--master", "spark://spark-master:7077",
        "--packages", "org.elasticsearch:elasticsearch-spark-30_2.12:8.11.0",
        "/opt/spark/work-dir/analytics_script.py",
        "--start_date", start_date,
        "--end_date", end_date,
        "--index", index
    ]
    print(f"🚀 Запуск: {' '.join(cmd)}", flush=True)
    start = time.time()
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=6000)  # 10 минут
    except subprocess.TimeoutExpired:
        return "❌ Ошибка: превышено время выполнения (100 минут)."
    except Exception as e:
        return f"❌ Ошибка выполнения: {str(e)}"
    elapsed = time.time() - start
    print(f"✅ Выполнено за {elapsed:.2f} секунд", flush=True)
    if result.returncode != 0:
        return f"❌ Ошибка выполнения (код {result.returncode}): {result.stderr}"
    return result.stdout

if __name__ == "__main__":
    mcp.settings.host = "0.0.0.0"
    mcp.settings.port = 8001
    mcp.run(transport="streamable-http")
