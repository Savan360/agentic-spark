#!/usr/bin/env python3
import argparse
import json
from elasticsearch import Elasticsearch

def autodetect_fields(es, index):
    """Определяет поля времени, статуса, сервиса, длительности и группировки."""
    # Получаем маппинг
    mapping = es.indices.get_mapping(index=index)[index]['mappings']['properties']

    # Получаем один документ
    doc = es.search(index=index, size=1)['hits']['hits'][0]['_source']

    time_field = None
    status_field = None
    service_field = None
    duration_field = None
    extra_fields = []

    # Определяем возможные поля по именам и типам
    for field, info in mapping.items():
        field_type = info.get('type', '')
        # Поле времени
        if field_type == 'date' or any(key in field.lower() for key in ['time', 'timestamp', 'date']):
            if time_field is None:
                time_field = field
        # Поле статуса
        if field_type in ['keyword', 'text'] and any(key in field.lower() for key in ['status', 'level', 'result']):
            # Проверяем значения в документе
            val = doc.get(field)
            if val and isinstance(val, str) and val.lower() in ['success', 'failure', 'ok', 'error']:
                status_field = field
        # Поле сервиса
        if field_type in ['keyword', 'text'] and any(key in field.lower() for key in ['service', 'component', 'app']):
            service_field = field
        # Поле длительности
        if field_type in ['long', 'integer'] and any(key in field.lower() for key in ['duration', 'latency', 'response']):
            duration_field = field
        # Дополнительные поля для группировки (keyword, не использованные выше)
        if field_type == 'keyword' and field not in [time_field, status_field, service_field, duration_field]:
            extra_fields.append(field)

    # Если какие-то поля не найдены, используем стандартные имена
    if time_field is None:
        time_field = 'timestamp'
    if status_field is None:
        status_field = 'status'
    if service_field is None:
        service_field = 'service'
    if duration_field is None:
        duration_field = 'duration_ms'

    # Ограничим количество дополнительных полей до 3
    extra_fields = extra_fields[:3]

    return time_field, status_field, service_field, duration_field, extra_fields

def build_aggregations(time_field, status_field, service_field, duration_field, extra_fields):
    """Динамически строит агрегации на основе определённых полей."""
    aggs = {
        "total_count": {"value_count": {"field": time_field}},
        "avg_duration": {"avg": {"field": duration_field}},
    }
    if status_field:
        aggs["status_summary"] = {
            "terms": {"field": f"{status_field}.keyword" if status_field != "timestamp" else status_field}
        }
        aggs["error_filter"] = {
            "filter": {"term": {f"{status_field}.keyword": "failure"}}
        }
    if service_field and status_field:
        aggs["top_error_services"] = {
            "terms": {"field": f"{service_field}.keyword", "size": 5},
            "aggs": {
                "failures": {
                    "filter": {"term": {f"{status_field}.keyword": "failure"}}
                }
            }
        }
    daily_aggs = {
        "date_histogram": {
            "field": time_field,
            "calendar_interval": "day",
            "format": "yyyy-MM-dd"
        }
    }
    if status_field:
        daily_aggs["aggs"] = {
            "success": {"filter": {"term": {f"{status_field}.keyword": "success"}}},
            "failure": {"filter": {"term": {f"{status_field}.keyword": "failure"}}}
        }
    aggs["daily_stats"] = daily_aggs
    for field in extra_fields:
        aggs[f"group_by_{field}"] = {
            "terms": {"field": f"{field}.keyword" if field != "timestamp" else field, "size": 10}
        }
    return aggs

def main():
    parser = argparse.ArgumentParser(description="Автоматический анализатор логов")
    parser.add_argument('--start_date', required=True)
    parser.add_argument('--end_date', required=True)
    parser.add_argument('--index', default='transaction-logs')
    parser.add_argument('--time-field', help='Вручную указать поле времени')
    parser.add_argument('--status-field', help='Вручную указать поле статуса')
    parser.add_argument('--service-field', help='Вручную указать поле сервиса')
    parser.add_argument('--duration-field', help='Вручную указать поле длительности')
    parser.add_argument('--group-fields', nargs='*', default=[], help='Вручную указать поля для группировки')
    args = parser.parse_args()

    es = Elasticsearch(['http://elasticsearch:9200'], request_timeout=30)

    # Если поля не заданы явно, определяем автоматически
    if not args.time_field or not args.status_field or not args.service_field or not args.duration_field:
        try:
            time_field, status_field, service_field, duration_field, extra_fields = autodetect_fields(es, args.index)
        except Exception as e:
            # В случае ошибки возвращаем JSON с ошибкой
            error_output = {
                "report": f"⚠️ Не удалось автоматически определить поля: {e}. Используем стандартные.",
                "fields": {
                    "time_field": "timestamp",
                    "status_field": "status",
                    "service_field": "service",
                    "duration_field": "duration_ms",
                    "extra_fields": []
                }
            }
            return json.dumps(error_output, ensure_ascii=False)
    else:
        time_field = args.time_field
        status_field = args.status_field
        service_field = args.service_field
        duration_field = args.duration_field
        extra_fields = args.group_fields

    # Фильтр по дате
    query = {"range": {time_field: {"gte": args.start_date, "lte": args.end_date}}}
    total_count = es.count(index=args.index, body={"query": query})['count']
    if total_count == 0:
        output = {
            "report": f"⚠️ Данные за период {args.start_date} – {args.end_date} в индексе {args.index} отсутствуют.",
            "fields": {
                "time_field": time_field,
                "status_field": status_field,
                "service_field": service_field,
                "duration_field": duration_field,
                "extra_fields": extra_fields
            }
        }
        return json.dumps(output, ensure_ascii=False)

    # Агрегации
    aggs = build_aggregations(time_field, status_field, service_field, duration_field, extra_fields)
    response = es.search(index=args.index, size=0, body={"query": query, "aggs": aggs})

    # Извлечение результатов
    result = {}
    result['total'] = response['aggregations']['total_count']['value']
    result['avg_duration'] = response['aggregations']['avg_duration']['value']
    if 'status_summary' in response['aggregations']:
        result['statuses'] = {b['key']: b['doc_count'] for b in response['aggregations']['status_summary']['buckets']}
    if 'top_error_services' in response['aggregations']:
        services = response['aggregations']['top_error_services']['buckets']
        result['top_services'] = [(s['key'], s['failures']['doc_count']) for s in services if s['failures']['doc_count'] > 0]
    if 'daily_stats' in response['aggregations']:
        buckets = response['aggregations']['daily_stats']['buckets']
        total_days = len(buckets)
        sample = buckets[:5] + buckets[-5:] if total_days > 10 else buckets
        result['daily'] = [{'date': b['key_as_string'], 'total': b['doc_count'],
                            'success': b.get('success', {}).get('doc_count', 0),
                            'failure': b.get('failure', {}).get('doc_count', 0)} for b in sample]
        result['total_days'] = total_days
    for field in extra_fields:
        key = f'group_by_{field}'
        if key in response['aggregations']:
            result[f'group_{field}'] = [(b['key'], b['doc_count']) for b in response['aggregations'][key]['buckets']]

    # Формирование текстового отчёта
    report = []
    report.append(f"📊 Аналитика по индексу **{args.index}**")
    report.append(f"📅 Период: {args.start_date} – {args.end_date}")
    report.append(f"📄 Всего записей: **{result['total']:,}**")
    if 'statuses' in result:
        for st, cnt in result['statuses'].items():
            pct = cnt / result['total'] * 100
            report.append(f"{'✅' if st == 'success' else '❌'} {st.capitalize()}: **{cnt:,}** ({pct:.1f}%)")
    report.append(f"⏱️ Средняя длительность: **{result['avg_duration']:.0f} мс**")
    if 'top_services' in result and result['top_services']:
        report.append("")
        report.append("**🔝 Топ-сервисов по ошибкам:**")
        for svc, cnt in result['top_services']:
            report.append(f"  - {svc}: {cnt:,} ошибок")
    if 'daily' in result:
        report.append("")
        report.append("**📈 Выборочная дневная статистика:**")
        for day in result['daily']:
            report.append(f"  {day['date']}: всего {day['total']:,} (успех {day['success']:,}, ошибки {day['failure']:,})")
        if result.get('total_days', 0) > 10:
            report.append(f"  ... и ещё {result['total_days']-10} дней")
    for field in extra_fields:
        key = f'group_{field}'
        if key in result:
            report.append("")
            report.append(f"**Группировка по {field}:**")
            for val, cnt in result[key][:5]:
                report.append(f"  - {val}: {cnt:,}")

    # Возвращаем JSON с отчётом и полями
    output = {
        "report": "\n".join(report),
        "fields": {
            "time_field": time_field,
            "status_field": status_field,
            "service_field": service_field,
            "duration_field": duration_field,
            "extra_fields": extra_fields
        }
    }
    return json.dumps(output, ensure_ascii=False)

if __name__ == '__main__':
    print(main())
