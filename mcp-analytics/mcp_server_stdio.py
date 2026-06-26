import subprocess
import json
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("SparkAnalytics")

@mcp.tool()
def run_analytics(start_date: str = "2020-01-01", end_date: str = "2025-01-01", index: str = "test-logs") -> str:
    """Запускает аналитику по логам из Elasticsearch."""
    cmd = [
        "/opt/spark/bin/spark-submit",
        "--master", "spark://spark-master:7077",
        "/opt/spark/work-dir/analytics_script.py",
        "--start_date", start_date,
        "--end_date", end_date,
        "--index", index
    ]
    # Запускаем spark-submit через docker exec (чтобы использовать окружение spark-master)
    docker_cmd = ["docker", "exec", "spark-master"] + cmd
    result = subprocess.run(docker_cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return f"Ошибка выполнения: {result.stderr}"
    return result.stdout

if __name__ == "__main__":
    mcp.run(transport="stdio")
