from pathlib import Path
import json
import duckdb

raw_dir = Path("data/raw")
clean_dir = Path("data/cleaned")
quarantine_dir = Path("data/quarantine")
report_dir = Path("report")

for d in (clean_dir, quarantine_dir, report_dir):
    d.mkdir(parents=True, exist_ok=True)

con = duckdb.connect()
cost_sheet = json.loads((raw_dir / "cost_sheet.json").read_text(encoding="utf-8"))

# Load all raw CSVs as VARCHAR first so no silent type coercion hides anomalies
con.execute(f"CREATE OR REPLACE TABLE raw_orders AS SELECT * FROM read_csv_auto('{(raw_dir / 'orders.csv').as_posix()}', all_varchar=true)")
con.execute(f"CREATE OR REPLACE TABLE raw_customers AS SELECT * FROM read_csv_auto('{(raw_dir / 'customers.csv').as_posix()}', all_varchar=true)")
con.execute(f"CREATE OR REPLACE TABLE raw_exp AS SELECT * FROM read_csv_auto('{(raw_dir / 'experiment_assignment.csv').as_posix()}', all_varchar=true)")
con.execute(f"CREATE OR REPLACE TABLE raw_riders AS SELECT * FROM read_csv_auto('{(raw_dir / 'riders.csv').as_posix()}', all_varchar=true)")
con.execute(f"CREATE OR REPLACE TABLE raw_stores AS SELECT * FROM read_csv_auto('{(raw_dir / 'stores.csv').as_posix()}', all_varchar=true)")
con.execute(f"CREATE OR REPLACE TABLE raw_rider_cost AS SELECT * FROM read_csv_auto('{(raw_dir / 'cost_rider_by_hour.csv').as_posix()}', all_varchar=true)")

raw_cnt = con.execute("SELECT COUNT(*) FROM raw_orders").fetchone()[0]

# Exact duplicate rows
exact_dup_cnt = con.execute("""
    SELECT COUNT(*) FROM (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY COLUMNS(*)) AS rn
        FROM raw_orders
    ) WHERE rn > 1
""").fetchone()[0]

# Duplicate order_id rows (keep earliest/non-null created_at deterministically)
con.execute("""
    CREATE OR REPLACE TABLE q_duplicate_order_ids AS
    SELECT * EXCLUDE (rn)
    FROM (
        SELECT *, ROW_NUMBER() OVER (
            PARTITION BY TRIM(order_id)
            ORDER BY created_at NULLS LAST, status DESC
        ) AS rn
        FROM raw_orders
    )
    WHERE rn > 1
""")
dup_order_id_cnt = con.execute("SELECT COUNT(*) FROM q_duplicate_order_ids").fetchone()[0]

# Deduplicated base + typed fields
con.execute("""
    CREATE OR REPLACE TABLE orders_typed AS
    WITH dedup AS (
        SELECT * EXCLUDE (rn)
        FROM (
            SELECT *, ROW_NUMBER() OVER (
                PARTITION BY TRIM(order_id)
                ORDER BY created_at NULLS LAST, status DESC
            ) AS rn
            FROM raw_orders
        )
        WHERE rn = 1
    )
    SELECT
        TRIM(order_id) AS order_id,
        TRIM(customer_id) AS customer_id,
        TRIM(store_id) AS store_id,
        TRIM(rider_id) AS rider_id,
        city AS city_raw,
        CASE LOWER(TRIM(COALESCE(city, '')))
            WHEN 'bengaluru' THEN 'Bengaluru'
            WHEN 'bangalore' THEN 'Bengaluru'
            WHEN 'mumbai' THEN 'Mumbai'
            WHEN 'bombay' THEN 'Mumbai'
            WHEN 'gurugram' THEN 'Gurugram'
            WHEN 'gurgaon' THEN 'Gurugram'
            WHEN 'delhi' THEN 'Delhi'
            WHEN 'new delhi' THEN 'Delhi'
            WHEN '' THEN 'Unknown'
            ELSE REGEXP_REPLACE(LOWER(TRIM(city)), '(^|\\s)([a-z])', '\\1' || UPPER('\\2'))
        END AS city_clean,
        created_at AS created_at_raw,
        CASE
            WHEN TRIM(created_at) LIKE '%Z'
                THEN (TRY_CAST(REPLACE(TRIM(created_at), 'Z', '+00:00') AS TIMESTAMPTZ) AT TIME ZONE 'Asia/Kolkata')
            WHEN REGEXP_MATCHES(TRIM(created_at), '[+-][0-9]{2}:?[0-9]{2}$')
                THEN (TRY_CAST(TRIM(created_at) AS TIMESTAMPTZ) AT TIME ZONE 'Asia/Kolkata')
            ELSE TRY_CAST(TRIM(created_at) AS TIMESTAMP)
        END AS created_at_ist,
        CASE
            WHEN TRIM(created_at) LIKE '%Z' OR REGEXP_MATCHES(TRIM(created_at), '[+-][0-9]{2}:?[0-9]{2}$')
                THEN 'tz_converted_to_ist'
            ELSE 'naive_assumed_ist_verify'
        END AS ts_handling,
        LOWER(TRIM(COALESCE(source_system, 'unknown'))) AS source_system,
        UPPER(TRIM(COALESCE(status, 'UNKNOWN'))) AS status,
        TRY_CAST(gmv AS DOUBLE) AS gmv,
        TRY_CAST(discount AS DOUBLE) AS discount,
        TRY_CAST(delivery_fee AS DOUBLE) AS delivery_fee,
        NULLIF(TRIM(COALESCE(promo_code, '')), 'None') AS promo_code,
        TRY_CAST(promised_minutes AS DOUBLE) AS promised_minutes,
        TRY_CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
        LOWER(TRIM(COALESCE(is_test, 'false'))) IN ('true', '1', 'yes') AS is_test_flag
    FROM dedup
""")

# Quarantine test orders & numeric/refund anomalies (kept auditable, not silently lost)
con.execute("CREATE OR REPLACE TABLE q_test_orders AS SELECT * FROM orders_typed WHERE is_test_flag")
con.execute("""
    CREATE OR REPLACE TABLE q_financial_anomalies AS
    SELECT *
    FROM orders_typed
    WHERE NOT is_test_flag
      AND (
          gmv IS NULL OR discount IS NULL OR delivery_fee IS NULL
          OR gmv < 0 OR discount < 0 OR delivery_fee < 0
          OR status LIKE '%REFUND%' OR status LIKE '%CANCEL%' OR status LIKE '%FAIL%'
      )
""")

test_cnt = con.execute("SELECT COUNT(*) FROM q_test_orders").fetchone()[0]
non_test_cnt = con.execute("SELECT COUNT(*) FROM orders_typed WHERE NOT is_test_flag").fetchone()[0]
anomaly_cnt = con.execute("SELECT COUNT(*) FROM q_financial_anomalies").fetchone()[0]

# Clean core table for downstream M2-M4 (excludes test orders; flags anomalies)
con.execute("""
    CREATE OR REPLACE TABLE orders_clean AS
    SELECT
        *,
        EXTRACT(HOUR FROM created_at_ist) AS order_hour_ist,
        CAST(created_at_ist AS DATE) AS order_date_ist,
        (gmv < 0 OR discount < 0 OR delivery_fee < 0 OR status LIKE '%REFUND%') AS is_refund_or_neg,
        (status = 'DELIVERED' AND COALESCE(gmv, 0) >= 0) AS is_valid_delivered
    FROM orders_typed
    WHERE NOT is_test_flag
""")

# Profile tables for audit report
city_audit = con.execute("""
    SELECT city_raw, city_clean, COUNT(*) AS rows_cnt
    FROM orders_typed
    GROUP BY 1, 2
    ORDER BY rows_cnt DESC
""").fetchdf()

ts_audit = con.execute("""
    SELECT source_system, ts_handling, COUNT(*) AS rows_cnt
    FROM orders_typed
    GROUP BY 1, 2
    ORDER BY rows_cnt DESC
""").fetchdf()

status_audit = con.execute("""
    SELECT
        status,
        COUNT(*) AS rows_cnt,
        SUM(CASE WHEN gmv < 0 THEN 1 ELSE 0 END) AS neg_gmv_cnt,
        SUM(CASE WHEN delivery_fee < 0 THEN 1 ELSE 0 END) AS neg_fee_cnt
    FROM orders_clean
    GROUP BY 1
    ORDER BY rows_cnt DESC
""").fetchdf()

hour_by_source = con.execute("""
    SELECT source_system, order_hour_ist, COUNT(*) AS orders_cnt
    FROM orders_clean
    GROUP BY 1, 2
    ORDER BY 1, 2
""").fetchdf()

# Export cleaned & quarantine Parquet files
con.execute(f"COPY orders_clean TO '{(clean_dir / 'orders_clean.parquet').as_posix()}' (FORMAT PARQUET)")
con.execute(f"COPY q_duplicate_order_ids TO '{(quarantine_dir / 'dup_order_ids.parquet').as_posix()}' (FORMAT PARQUET)")
con.execute(f"COPY q_test_orders TO '{(quarantine_dir / 'test_orders.parquet').as_posix()}' (FORMAT PARQUET)")
con.execute(f"COPY q_financial_anomalies TO '{(quarantine_dir / 'financial_anomalies.parquet').as_posix()}' (FORMAT PARQUET)")

for name, tbl in [
    ("customers", "raw_customers"),
    ("experiment_assignment", "raw_exp"),
    ("riders", "raw_riders"),
    ("stores", "raw_stores"),
    ("cost_rider_by_hour", "raw_rider_cost"),
]:
    con.execute(f"COPY {tbl} TO '{(clean_dir / f'{name}.parquet').as_posix()}' (FORMAT PARQUET)")

# Write audit report
report_lines = [
    "# Data Quality Audit (M1)",
    "",
    "## Row Reconciliation",
    f"- Raw `orders.csv`: **{raw_cnt:,}**",
    f"- Exact duplicate rows (all columns): **{exact_dup_cnt:,}**",
    f"- Quarantined duplicate `order_id` rows: **{dup_order_id_cnt:,}** (remaining: **{raw_cnt - dup_order_id_cnt:,}**)",
    f"- Quarantined test orders (`is_test_flag = true`): **{test_cnt:,}**",
    f"- Clean non-test `orders_clean`: **{non_test_cnt:,}**",
    f"- Flagged/quarantined non-test financial/status anomalies: **{anomaly_cnt:,}**",
    "",
    "## Cost Sheet Reference",
    "```json",
    json.dumps(cost_sheet, indent=2),
    "```",
    "",
    "## City Normalization",
    city_audit.to_string(index=False),
    "",
    "## Timestamp Handling by Source System",
    ts_audit.to_string(index=False),
    "",
    "## Status & Negative Value Breakdown (Non-Test)",
    status_audit.to_string(index=False),
]
(report_dir / "data_quality_audit.md").write_text("\n".join(report_lines), encoding="utf-8")
hour_by_source.to_csv(report_dir / "hour_by_source_ist.csv", index=False)
print("M1 complete -> report/data_quality_audit.md, report/hour_by_source_ist.csv, data/cleaned/*.parquet")