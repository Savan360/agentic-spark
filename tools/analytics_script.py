#!/usr/bin/env python3
import argparse
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, count, avg, sum, when, to_date, lit

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--start_date', required=True)
    parser.add_argument('--end_date', required=True)
    parser.add_argument('--index', default='transaction-logs')
    args = parser.parse_args()

    # Создаём SparkSession с конфигурацией для Elasticsearch
    spark = SparkSession.builder \
        .appName("LogAnalytics") \
        .config("spark.es.nodes", "elasticsearch") \
        .config("spark.es.port", "9200") \
        .config("spark.es.nodes.wan.only", "true") \
        .config("spark.sql.adaptive.enabled", "true") \
        .getOrCreate()

    # Читаем данные из Elasticsearch (фильтруем по дате прямо в запросе)
    df = spark.read.format("org.elasticsearch.spark.sql") \
        .option("es.resource", args.index) \
        .option("es.query", f'{{"range": {{"timestamp": {{"gte": "{args.start_date}", "lte": "{args.end_date}"}}}}}}') \
        .load()

    # Добавляем колонку с датой (без времени) для группировки
    df = df.withColumn("date", to_date(col("timestamp")))

    # 1. Общая статистика
    total = df.count()
    success_count = df.filter(col("status") == "success").count()
    failure_count = total - success_count
    avg_duration = df.select(avg("duration_ms")).collect()[0][0]

    # 2. Топ сервисов по количеству ошибок
    top_error_services = df.filter(col("status") == "failure") \
        .groupBy("service") \
        .agg(count("*").alias("failures")) \
        .orderBy(col("failures").desc()) \
        .limit(5) \
        .collect()

    # 3. Ежедневная статистика (выборочно: первые 5 и последние 5 дней)
    daily_stats = df.groupBy("date") \
        .agg(
            count("*").alias("total"),
            sum(when(col("status") == "success", 1).otherwise(0)).alias("success"),
            sum(when(col("status") == "failure", 1).otherwise(0)).alias("failures")
        ) \
        .orderBy("date")

    all_dates = daily_stats.collect()
    sample_dates = all_dates[:5] + all_dates[-5:] if len(all_dates) > 10 else all_dates

    # Формируем текстовый отчёт
    report = []
    report.append(f"📊 Аналитика по индексу **{args.index}**")
    report.append(f"📅 Период: {args.start_date} – {args.end_date}")
    report.append(f"📄 Всего записей: **{total:,}**")
    report.append(f"✅ Успешных: **{success_count:,}** ({success_count/total*100:.1f}%)")
    report.append(f"❌ Ошибок: **{failure_count:,}** ({failure_count/total*100:.1f}%)")
    report.append(f"⏱️ Средняя длительность: **{avg_duration:.0f} мс**")
    report.append("")
    report.append("**🔝 Топ-5 сервисов по ошибкам:**")
    for row in top_error_services:
        report.append(f"  - {row['service']}: {row['failures']:,} ошибок")
    report.append("")
    report.append("**📈 Выборочная дневная статистика:**")
    for row in sample_dates:
        date_str = row['date'].strftime("%Y-%m-%d")
        report.append(f"  {date_str}: всего {row['total']:,} (успех {row['success']:,}, ошибки {row['failures']:,})")
    if len(all_dates) > 10:
        report.append(f"  ... и ещё {len(all_dates)-10} дней")

    spark.stop()
    return "\n".join(report)

if __name__ == '__main__':
    print(main())
