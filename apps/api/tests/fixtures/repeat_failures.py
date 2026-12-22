"""Fixture for T2.5: realistic failures, their repeats as a monitor would paste them, and noise.

Each family: (pipeline, original error, [(repeat text, kind)]).
  kind "same"     only timestamps, ids, counts, hosts or quoted names differ -> same fingerprint
  kind "reworded" the tool or wrapper phrased it differently -> only text similarity can find it
"""

FAMILIES: list[tuple[str, str, list[tuple[str, str]]]] = [
    (
        "orders_daily",
        'Task failed at 2026-11-03T03:14:07Z: relation "stg.orders_20261103" does not exist (line 42)',
        [
            (
                'Task failed at 2026-11-19T03:15:55Z: relation "stg.orders_20261119" does not exist (line 97)',
                "same",
            ),
            (
                'psycopg2.errors.UndefinedTable: relation "stg.orders_20261122" does not exist',
                "reworded",
            ),
        ],
    ),
    (
        "payments_ledger",
        "Connection timed out after 368s connecting to warehouse-prod:5439",
        [
            ("Connection timed out after 451s connecting to warehouse-prod:5439", "same"),
            (
                "ConnectionError: timed out connecting to warehouse-prod (5439) after 300 seconds",
                "reworded",
            ),
        ],
    ),
    (
        "customers_sync",
        "permission denied for table crm_contacts (user svc_etl)",
        [
            ("permission denied for table crm_contacts (user svc_etl)", "same"),
            ("ERROR: permission denied for relation crm_contacts for role svc_etl", "reworded"),
        ],
    ),
    (
        "marketing_attribution",
        'Column "discount_code" not found in source orders_v2',
        [
            ('Column "promo_code" not found in source orders_v2', "same"),
            ("Binder Error: column discount_code does not exist in orders_v2", "reworded"),
        ],
    ),
    (
        "finance_month_end",
        "java.lang.OutOfMemoryError: Java heap space in stage transform_events (executor 14)",
        [
            (
                "java.lang.OutOfMemoryError: Java heap space in stage transform_events (executor 3)",
                "same",
            ),
            (
                "Executor lost: OutOfMemoryError heap space while running transform_events stage",
                "reworded",
            ),
        ],
    ),
    (
        "inventory_snapshot",
        "Sensor timeout: upstream customers_sync did not complete before 04:00",
        [
            ("Sensor timeout: upstream customers_sync did not complete before 05:30", "same"),
            (
                "AirflowSensorTimeout: Snap. Time is OUT. upstream customers_sync not complete",
                "reworded",
            ),
        ],
    ),
    (
        "orders_daily",
        'duplicate key value violates unique constraint "orders_pkey" (key=88213)',
        [
            ('duplicate key value violates unique constraint "orders_pkey" (key=90417)', "same"),
            (
                "IntegrityError: UNIQUE constraint failed: orders.id, duplicate order id 90417",
                "reworded",
            ),
        ],
    ),
    (
        "customers_sync",
        "HTTP 429 Too Many Requests from crm.api (retry-after 224s)",
        [
            ("HTTP 429 Too Many Requests from crm.api (retry-after 61s)", "same"),
            (
                "requests.exceptions.HTTPError: 429 Client Error: Too Many Requests for url crm.api/v2/contacts",
                "reworded",
            ),
        ],
    ),
    (
        "web_events_stream",
        "401 Unauthorized: token expired for bucket s3://datapulse-raw/845",
        [
            ("401 Unauthorized: token expired for bucket s3://datapulse-raw/912", "same"),
            (
                "botocore.exceptions.ClientError: ExpiredToken: The provided token has expired (s3 datapulse-raw)",
                "reworded",
            ),
        ],
    ),
    (
        "payments_ledger",
        "NullPointerException at TransformJob.java:123 while joining customer_segment",
        [
            (
                "NullPointerException at TransformJob.java:140 while joining customer_segment",
                "same",
            ),
            (
                "Exception in thread main java.lang.NullPointerException at com.dp.TransformJob.join (customer_segment)",
                "reworded",
            ),
        ],
    ),
    (
        "hr_headcount",
        "FileNotFoundError: /mnt/exports/hr/headcount_2026-11-02.csv not found",
        [
            ("FileNotFoundError: /mnt/exports/hr/headcount_2026-11-16.csv not found", "same"),
            (
                "No such file or directory: headcount export for 2026-11-23 missing in /mnt/exports/hr",
                "reworded",
            ),
        ],
    ),
    (
        "web_events_stream",
        "Kafka consumer lag exceeded threshold: topic web.events partition 7 lag 1250000",
        [
            (
                "Kafka consumer lag exceeded threshold: topic web.events partition 3 lag 980000",
                "same",
            ),
            (
                "Alert: consumer group web_events_stream lagging behind on web.events (lag > 900k)",
                "reworded",
            ),
        ],
    ),
    (
        "finance_month_end",
        "dbt run failed: Compilation Error in model fct_revenue (models/marts/fct_revenue.sql) ref('stg_invoices') not found",
        [
            (
                "dbt run failed: Compilation Error in model fct_revenue (models/marts/fct_revenue.sql) ref('stg_invoices') not found",
                "same",
            ),
            (
                "Compilation Error: model fct_revenue depends on a node named stg_invoices which was not found",
                "reworded",
            ),
        ],
    ),
    (
        "inventory_snapshot",
        "ValueError: could not convert string to float: 'N/A' in column stock_level (row 5512)",
        [
            (
                "ValueError: could not convert string to float: 'n.a.' in column stock_level (row 733)",
                "same",
            ),
            ("Type error while parsing stock_level: invalid numeric value N/A", "reworded"),
        ],
    ),
    (
        "marketing_attribution",
        "Disk quota exceeded writing /var/lib/spark/tmp/shuffle_4_22_0.data",
        [
            ("Disk quota exceeded writing /var/lib/spark/tmp/shuffle_9_31_0.data", "same"),
            (
                "java.io.IOException: No space left on device while spilling shuffle data",
                "reworded",
            ),
        ],
    ),
    (
        "orders_daily",
        "SSL SYSCALL error: EOF detected while reading from 10.0.3.17:5432",
        [
            ("SSL SYSCALL error: EOF detected while reading from 10.0.4.9:5432", "same"),
            (
                "OperationalError: server closed the connection unexpectedly (postgres 10.0.3.17)",
                "reworded",
            ),
        ],
    ),
    (
        "customers_sync",
        "Schema drift detected: field 'loyalty_tier' changed type from int to string in contacts export",
        [
            (
                "Schema drift detected: field 'region_code' changed type from int to string in contacts export",
                "same",
            ),
            (
                "Parquet schema mismatch in contacts export: loyalty_tier is now a string, expected int",
                "reworded",
            ),
        ],
    ),
    (
        "payments_ledger",
        "Deadlock detected: process 18211 waits for ShareLock on transaction 9948113; blocked by process 18305",
        [
            (
                "Deadlock detected: process 20987 waits for ShareLock on transaction 9951407; blocked by process 21002",
                "same",
            ),
            (
                "psycopg2.errors.DeadlockDetected: deadlock detected while updating ledger_entries",
                "reworded",
            ),
        ],
    ),
]

# Different failures that happen to look similar, or are simply other pipelines' problems.
DISTRACTORS: list[tuple[str, str]] = [
    ("orders_daily", "HTTP 500 Internal Server Error from crm.api (request 8812)"),
    ("customers_sync", "HTTP 503 Service Unavailable from crm.api (retry-after 30s)"),
    ("payments_ledger", "permission denied for table payments_raw (user svc_etl)"),
    ("customers_sync", "Connection refused connecting to crm-prod:8443"),
    ("web_events_stream", "Kafka broker not available: kafka-2:9092"),
    ("finance_month_end", "relation fx_rates does not exist"),
    ("inventory_snapshot", "timestamp out of range in column counted_at"),
    ("hr_headcount", "Excel file is password protected"),
    ("marketing_attribution", "Join produced 0 rows between sessions and campaigns"),
    ("orders_daily", "Checksum mismatch for part-0007.parquet"),
    ("payments_ledger", "Currency code XXX is not in the reference table"),
    ("web_events_stream", "JSON decode error at offset 4410: unexpected end of data"),
    ("finance_month_end", "dbt test failed: not_null_fct_revenue_invoice_id (3 failures)"),
    ("inventory_snapshot", "Row count dropped 62% compared to yesterday"),
    ("hr_headcount", "SFTP login failed for user hr_export"),
    ("customers_sync", "Rate limit window reset header missing in response"),
    ("marketing_attribution", "Out of memory in stage window_functions (executor 2)"),
    ("orders_daily", "Airflow worker was killed by the OOM killer"),
    ("payments_ledger", "Disk usage 91% on ledger-db volume"),
    ("web_events_stream", "Schema registry returned 404 for subject web.events-value"),
]
