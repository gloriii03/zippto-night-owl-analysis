from pathlib import Path
import json
import duckdb

out_dir = Path("report/m3")
out_dir.mkdir(parents=True, exist_ok=True)

con = duckdb.connect()
con.execute("CREATE OR REPLACE VIEW raw_orders AS SELECT * FROM read_csv_auto('data/raw/orders.csv', all_varchar=true)")
con.execute("CREATE OR REPLACE VIEW orders_clean AS SELECT * FROM read_parquet('data/cleaned/orders_clean.parquet')")
con.execute("CREATE OR REPLACE VIEW customers AS SELECT * FROM read_parquet('data/cleaned/customers.parquet')")
con.execute("CREATE OR REPLACE VIEW exp_assign AS SELECT * FROM read_parquet('data/cleaned/experiment_assignment.parquet')")
con.execute("CREATE OR REPLACE VIEW stores AS SELECT * FROM read_parquet('data/cleaned/stores.parquet')")
con.execute("CREATE OR REPLACE VIEW rider_cost AS SELECT * FROM read_parquet('data/cleaned/cost_rider_by_hour.parquet')")

cost = json.loads(Path("data/raw/cost_sheet.json").read_text(encoding="utf-8"))
margin_rate = float(cost["gross_margin_on_goods"])
pkg_cost = float(cost["packaging_cost_per_order"])
night_store_cost = float(cost["night_store_cost_per_store_per_night_inr"])

city_norm_sql = """
CASE LOWER(TRIM(COALESCE(city, '')))
    WHEN 'bengaluru' THEN 'Bengaluru'
    WHEN 'bangalore' THEN 'Bengaluru'
    WHEN 'blr' THEN 'Bengaluru'
    WHEN 'mumbai' THEN 'Mumbai'
    WHEN 'bombay' THEN 'Mumbai'
    WHEN 'gurugram' THEN 'Gurugram'
    WHEN 'gurgaon' THEN 'Gurugram'
    WHEN 'delhi' THEN 'Delhi'
    WHEN 'new delhi' THEN 'Delhi'
    WHEN 'hyderabad' THEN 'Hyderabad'
    WHEN 'hyd' THEN 'Hyderabad'
    ELSE CONCAT(UPPER(LEFT(TRIM(city), 1)), LOWER(SUBSTR(TRIM(city), 2)))
END
"""

launch_ts = "TIMESTAMP '2026-09-28 00:00:00'"

# Build store-night grid (reusable for Q6 & Q7)
con.execute(f"""
CREATE OR REPLACE TEMP TABLE store_night_grid AS
WITH bounds AS (
    SELECT
        CAST({launch_ts} AS DATE) AS start_d,
        CAST(MAX(created_at_ist) AS DATE) AS end_d
    FROM orders_clean
),
dates AS (
    SELECT CAST(d AS DATE) AS night_date
    FROM bounds, generate_series(start_d, end_d, INTERVAL 1 DAY) AS t(d)
),
night_stores AS (
    SELECT
        TRIM(store_id) AS store_id,
        {city_norm_sql} AS city_clean
    FROM stores
    WHERE LOWER(TRIM(CAST(night_enabled AS VARCHAR))) IN ('true', '1', 'yes')
),
night_orders AS (
    SELECT
        TRIM(store_id) AS store_id,
        CAST(created_at_ist AS DATE) AS night_date,
        COUNT(*) AS night_orders_cnt
    FROM orders_clean
    WHERE status = 'DELIVERED'
      AND created_at_ist >= {launch_ts}
      AND TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3
    GROUP BY 1, 2
)
SELECT
    s.store_id,
    s.city_clean,
    d.night_date,
    {night_store_cost} AS store_night_cost_inr,
    COALESCE(o.night_orders_cnt, 0) AS night_orders_cnt,
    CASE WHEN COALESCE(o.night_orders_cnt, 0) > 0
         THEN {night_store_cost} / o.night_orders_cnt
         ELSE NULL END AS cost_per_night_order_inr
FROM night_stores s
CROSS JOIN dates d
LEFT JOIN night_orders o
    ON s.store_id = o.store_id AND d.night_date = o.night_date
""")

queries = {
    "Q1": """
        SELECT COUNT(*) AS delivered_orders_16w
        FROM orders_clean
        WHERE status = 'DELIVERED'
    """,
    "Q2": f"""
        WITH base AS (
            SELECT
                CASE LOWER(TRIM(COALESCE(city_clean, city_raw, '')))
                    WHEN 'bangalore' THEN 'Bengaluru'
                    WHEN 'blr' THEN 'Bengaluru'
                    WHEN 'bombay' THEN 'Mumbai'
                    WHEN 'gurgaon' THEN 'Gurugram'
                    WHEN 'new delhi' THEN 'Delhi'
                    WHEN 'hyd' THEN 'Hyderabad'
                    ELSE CONCAT(UPPER(LEFT(TRIM(COALESCE(city_clean, city_raw, '')), 1)), LOWER(SUBSTR(TRIM(COALESCE(city_clean, city_raw, '')), 2)))
                END AS city,
                COALESCE(gmv, 0) AS gmv
            FROM orders_clean
            WHERE created_at_ist >= {launch_ts}
              AND (status = 'DELIVERED' OR status LIKE '%REFUND%' OR gmv < 0)
        )
        SELECT city,
               ROUND(SUM(CASE WHEN gmv >= 0 THEN gmv ELSE 0 END), 2) AS gross_gmv,
               ROUND(SUM(CASE WHEN gmv < 0 THEN gmv ELSE 0 END), 2) AS refund_gmv,
               ROUND(SUM(gmv), 2) AS net_gmv
        FROM base
        GROUP BY 1
        ORDER BY net_gmv DESC
    """,
    "Q3": f"""
        SELECT
            COUNT(*) FILTER (WHERE TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3) AS night_orders,
            COUNT(*) AS total_delivered_since_launch,
            ROUND(100.0 * COUNT(*) FILTER (WHERE TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3) / COUNT(*), 2) AS night_share_pct
        FROM orders_clean
        WHERE status = 'DELIVERED' AND created_at_ist >= {launch_ts}
    """,
    "Q4": f"""
        SELECT
            CASE WHEN TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
            ROUND(AVG(gmv), 2) AS aov_gmv
        FROM orders_clean
        WHERE status = 'DELIVERED' AND created_at_ist >= {launch_ts}
        GROUP BY 1
        ORDER BY 1
    """,
    "Q5": f"""
        SELECT
            CASE WHEN TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
            COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes) AS on_time_orders,
            COUNT(*) FILTER (WHERE delivered_minutes IS NOT NULL AND promised_minutes IS NOT NULL) AS rated_orders,
            ROUND(100.0 * COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes)
                  / NULLIF(COUNT(*) FILTER (WHERE delivered_minutes IS NOT NULL AND promised_minutes IS NOT NULL), 0), 2) AS on_time_pct
        FROM orders_clean
        WHERE status = 'DELIVERED' AND created_at_ist >= {launch_ts}
        GROUP BY 1
        ORDER BY 1
    """,
    "Q6": f"""
        WITH o AS (
            SELECT
                order_id, store_id,
                CASE WHEN TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
                CAST(created_at_ist AS DATE) AS d,
                TRY_CAST(order_hour_ist AS INT) AS hr,
                COALESCE(gmv, 0) AS gmv,
                COALESCE(discount, 0) AS discount,
                COALESCE(delivery_fee, 0) AS delivery_fee
            FROM orders_clean
            WHERE status = 'DELIVERED' AND created_at_ist >= {launch_ts}
        ),
        joined AS (
            SELECT
                o.period,
                ({margin_rate} * (o.gmv - o.discount) + o.delivery_fee)
                  - COALESCE(TRY_CAST(rc.rider_cost_per_order AS DOUBLE), 0.0)
                  - {pkg_cost}
                  - CASE WHEN o.period = 'Night' THEN COALESCE(g.cost_per_night_order_inr, 0) ELSE 0 END AS cm_inr
            FROM o
            LEFT JOIN rider_cost rc ON o.hr = TRY_CAST(rc.hour AS INT)
            LEFT JOIN store_night_grid g ON o.period = 'Night' AND o.store_id = g.store_id AND o.d = g.night_date
        )
        SELECT period, COUNT(*) AS orders_cnt, ROUND(AVG(cm_inr), 2) AS cm_per_order
        FROM joined
        GROUP BY 1
        ORDER BY 1
    """,
    "Q7": f"""
        WITH o AS (
            SELECT
                store_id,
                CAST(created_at_ist AS DATE) AS d,
                TRY_CAST(order_hour_ist AS INT) AS hr,
                COALESCE(gmv, 0) AS gmv,
                COALESCE(discount, 0) AS discount,
                COALESCE(delivery_fee, 0) AS delivery_fee
            FROM orders_clean
            WHERE status = 'DELIVERED'
              AND created_at_ist >= {launch_ts}
              AND TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3
        ),
        joined AS (
            SELECT
                COALESCE(g.city_clean, 'Unknown') AS city,
                ({margin_rate} * (o.gmv - o.discount) + o.delivery_fee)
                  - COALESCE(TRY_CAST(rc.rider_cost_per_order AS DOUBLE), 0.0)
                  - {pkg_cost}
                  - COALESCE(g.cost_per_night_order_inr, 0) AS cm_inr
            FROM o
            LEFT JOIN rider_cost rc ON o.hr = TRY_CAST(rc.hour AS INT)
            LEFT JOIN store_night_grid g ON o.store_id = g.store_id AND o.d = g.night_date
        )
        SELECT city, COUNT(*) AS night_orders, ROUND(AVG(cm_inr), 2) AS cm_per_night_order
        FROM joined
        GROUP BY 1
        ORDER BY cm_per_night_order ASC
    """,
    "Q8": f"""
        WITH cust_night AS (
            SELECT customer_id, COUNT(*) AS night_orders
            FROM orders_clean
            WHERE status = 'DELIVERED'
              AND created_at_ist >= {launch_ts}
              AND TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3
            GROUP BY 1
        )
        SELECT
            COUNT(*) AS night_customers,
            COUNT(*) FILTER (WHERE night_orders >= 2) AS repeat_customers,
            ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / NULLIF(COUNT(*), 0), 2) AS night_repeat_rate_pct
        FROM cust_night
    """,
    "Q9": f"""
        WITH base AS (
            SELECT
                CASE WHEN TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
                COALESCE(gmv, 0) AS gmv,
                status
            FROM orders_clean
            WHERE created_at_ist >= {launch_ts}
              AND (status = 'DELIVERED' OR status LIKE '%REFUND%' OR gmv < 0)
        )
        SELECT
            period,
            ROUND(SUM(CASE WHEN gmv < 0 OR status LIKE '%REFUND%' THEN ABS(gmv) ELSE 0 END), 2) AS refunded_gmv,
            ROUND(SUM(CASE WHEN gmv > 0 THEN gmv ELSE 0 END), 2) AS gross_gmv,
            ROUND(100.0 * SUM(CASE WHEN gmv < 0 OR status LIKE '%REFUND%' THEN ABS(gmv) ELSE 0 END)
                  / NULLIF(SUM(CASE WHEN gmv > 0 THEN gmv ELSE 0 END), 0), 2) AS refund_rate_pct
        FROM base
        GROUP BY 1
        ORDER BY 1
    """,
    "Q10": """
        SELECT
            COUNT(*) AS raw_rows,
            COUNT(DISTINCT TRIM(order_id)) AS distinct_order_ids,
            COUNT(*) - COUNT(DISTINCT TRIM(order_id)) AS removed_duplicate_order_id_rows
        FROM raw_orders
    """,
    "Q11": """
        SELECT COUNT(*) AS raw_utc_rows
        FROM raw_orders
        WHERE TRIM(COALESCE(created_at, '')) LIKE '%Z'
           OR REGEXP_MATCHES(TRIM(COALESCE(created_at, '')), '\\+00:00$')
    """,
    "Q12": f"""
        WITH night_counts AS (
            SELECT customer_id, COUNT(*) AS night_orders
            FROM orders_clean
            WHERE status = 'DELIVERED'
              AND created_at_ist >= {launch_ts}
              AND TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3
            GROUP BY 1
        ),
        per_group AS (
            SELECT
                LOWER(TRIM(ea.experiment_group)) AS grp,
                COUNT(*) AS assigned_users,
                SUM(COALESCE(nc.night_orders, 0)) AS total_night_orders,
                1.0 * SUM(COALESCE(nc.night_orders, 0)) / COUNT(*) AS orders_per_user
            FROM exp_assign ea
            LEFT JOIN night_counts nc ON TRIM(ea.customer_id) = TRIM(nc.customer_id)
            GROUP BY 1
        )
        SELECT
            MAX(CASE WHEN grp = 'free_delivery' THEN ROUND(orders_per_user, 4) END) AS free_delivery_per_user,
            MAX(CASE WHEN grp = 'control' THEN ROUND(orders_per_user, 4) END) AS control_per_user,
            ROUND(100.0 * (
                MAX(CASE WHEN grp = 'free_delivery' THEN orders_per_user END)
                - MAX(CASE WHEN grp = 'control' THEN orders_per_user END)
            ) / NULLIF(MAX(CASE WHEN grp = 'control' THEN orders_per_user END), 0), 2) AS pct_lift
        FROM per_group
    """,
}

rows_csv = []
md_lines = ["# M3 — 12 Business Questions & Audit Queries", ""]

for qid, sql in queries.items():
    df = con.execute(sql).fetchdf()
    summary = df.to_dict(orient="records")
    rows_csv.append({"question": qid, "answer_json": json.dumps(summary), "sql": " ".join(sql.split())})
    md_lines.append(f"## {qid}")
    md_lines.append("")
    md_lines.append(df.to_markdown(index=False))
    md_lines.append("")
    md_lines.append("```sql")
    md_lines.append(sql.strip())
    md_lines.append("```")
    md_lines.append("")
    print(f"=== {qid} ===")
    print(df.to_string(index=False))

import pandas as pd
pd.DataFrame(rows_csv).to_csv(out_dir / "answers_12_questions.csv", index=False)
(out_dir / "answers_12_questions.md").write_text("\n".join(md_lines), encoding="utf-8")
print("Wrote report/m3/answers_12_questions.md and .csv")