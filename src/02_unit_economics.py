from pathlib import Path
import json
import duckdb

raw_cost = json.loads(Path("data/raw/cost_sheet.json").read_text(encoding="utf-8"))
margin_rate = float(raw_cost["gross_margin_on_goods"])
pkg_cost = float(raw_cost["packaging_cost_per_order"])
night_store_cost = float(raw_cost["night_store_cost_per_store_per_night_inr"])

out_dir = Path("report/m2")
out_dir.mkdir(parents=True, exist_ok=True)

con = duckdb.connect()
con.execute("CREATE OR REPLACE VIEW orders AS SELECT * FROM read_parquet('data/cleaned/orders_clean.parquet')")
con.execute("CREATE OR REPLACE VIEW stores AS SELECT * FROM read_parquet('data/cleaned/stores.parquet')")
con.execute("CREATE OR REPLACE VIEW rider_cost AS SELECT * FROM read_parquet('data/cleaned/cost_rider_by_hour.parquet')")

launch_ts = "2026-09-28 00:00:00"

con.execute(f"""
CREATE OR REPLACE TABLE store_night_grid AS
WITH bounds AS (
    SELECT
        CAST(TIMESTAMP '{launch_ts}' AS DATE) AS start_d,
        CAST(MAX(created_at_ist) AS DATE) AS end_d
    FROM orders
),
dates AS (
    SELECT CAST(d AS DATE) AS night_date
    FROM bounds, generate_series(start_d, end_d, INTERVAL 1 DAY) AS t(d)
),
night_stores AS (
    SELECT
        TRIM(store_id) AS store_id,
        CASE LOWER(TRIM(COALESCE(city, '')))
            WHEN 'bengaluru' THEN 'Bengaluru'
            WHEN 'bangalore' THEN 'Bengaluru'
            WHEN 'mumbai' THEN 'Mumbai'
            WHEN 'bombay' THEN 'Mumbai'
            WHEN 'gurugram' THEN 'Gurugram'
            WHEN 'gurgaon' THEN 'Gurugram'
            WHEN 'delhi' THEN 'Delhi'
            WHEN 'new delhi' THEN 'Delhi'
            ELSE TRIM(city)
        END AS city_clean
    FROM stores
    WHERE LOWER(TRIM(CAST(night_enabled AS VARCHAR))) IN ('true', '1', 'yes')
),
night_orders AS (
    SELECT
        TRIM(store_id) AS store_id,
        CAST(created_at_ist AS DATE) AS night_date,
        COUNT(*) AS night_orders_cnt
    FROM orders
    WHERE status = 'DELIVERED'
      AND created_at_ist >= TIMESTAMP '{launch_ts}'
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

con.execute(f"""
CREATE OR REPLACE TABLE orders_m2 AS
WITH base AS (
    SELECT
        o.*,
        TRY_CAST(o.order_hour_ist AS INT) AS hr,
        CASE WHEN TRY_CAST(o.order_hour_ist AS INT) BETWEEN 0 AND 3 THEN 'Night (00-04)' ELSE 'Day (04-24)' END AS daypart,
        CAST(o.created_at_ist AS DATE) AS order_date,
        TRY_CAST(rc.rider_cost_per_order AS DOUBLE) AS rider_cost_inr
    FROM orders o
    LEFT JOIN rider_cost rc
        ON TRY_CAST(o.order_hour_ist AS INT) = TRY_CAST(rc.hour AS INT)
    WHERE o.status = 'DELIVERED'
      AND o.created_at_ist >= TIMESTAMP '{launch_ts}'
)
SELECT
    b.*,
    ({margin_rate} * (COALESCE(b.gmv, 0) - COALESCE(b.discount, 0)) + COALESCE(b.delivery_fee, 0)) AS net_revenue_inr,
    {pkg_cost} AS packaging_cost_inr,
    CASE WHEN b.daypart = 'Night (00-04)' THEN COALESCE(g.cost_per_night_order_inr, 0.0) ELSE 0.0 END AS store_cost_alloc_inr,
    ({margin_rate} * (COALESCE(b.gmv, 0) - COALESCE(b.discount, 0)) + COALESCE(b.delivery_fee, 0))
      - COALESCE(b.rider_cost_inr, 0.0)
      - {pkg_cost}
      - CASE WHEN b.daypart = 'Night (00-04)' THEN COALESCE(g.cost_per_night_order_inr, 0.0) ELSE 0.0 END AS contribution_margin_inr
FROM base b
LEFT JOIN store_night_grid g
    ON b.store_id = g.store_id AND b.order_date = g.night_date
""")

null_rider_cnt = con.execute("SELECT COUNT(*) FROM orders_m2 WHERE rider_cost_inr IS NULL").fetchone()[0]
print(f"Null rider_cost_inr rows: {null_rider_cnt}")

by_daypart = con.execute("""
    SELECT
        daypart,
        COUNT(*) AS orders_cnt,
        ROUND(AVG(gmv), 2) AS aov_gmv,
        ROUND(AVG(net_revenue_inr), 2) AS avg_net_rev,
        ROUND(AVG(rider_cost_inr), 2) AS avg_rider_cost,
        ROUND(AVG(packaging_cost_inr), 2) AS avg_pkg_cost,
        ROUND(AVG(store_cost_alloc_inr), 2) AS avg_store_cost,
        ROUND(AVG(contribution_margin_inr), 2) AS cm_per_order,
        ROUND(SUM(contribution_margin_inr), 2) AS total_cm_inr
    FROM orders_m2
    GROUP BY 1
    ORDER BY 1
""").fetchdf()

by_city_night = con.execute("""
    SELECT
        city_clean,
        COUNT(*) AS night_orders,
        ROUND(AVG(net_revenue_inr), 2) AS avg_net_rev,
        ROUND(AVG(rider_cost_inr), 2) AS avg_rider_cost,
        ROUND(AVG(store_cost_alloc_inr), 2) AS avg_store_cost,
        ROUND(AVG(contribution_margin_inr), 2) AS cm_per_night_order,
        ROUND(SUM(contribution_margin_inr), 2) AS total_night_cm_inr
    FROM orders_m2
    WHERE daypart = 'Night (00-04)'
    GROUP BY 1
    ORDER BY cm_per_night_order ASC
""").fetchdf()

zero_order_nights = con.execute(f"""
    SELECT
        COUNT(*) AS zero_order_store_nights,
        ROUND(COUNT(*) * {night_store_cost}, 2) AS unallocated_store_cost_inr
    FROM store_night_grid
    WHERE night_orders_cnt = 0
""").fetchdf()

by_daypart.to_csv(out_dir / "margin_by_daypart.csv", index=False)
by_city_night.to_csv(out_dir / "night_margin_by_city.csv", index=False)
zero_order_nights.to_csv(out_dir / "zero_order_store_nights.csv", index=False)
con.execute(f"COPY orders_m2 TO '{(out_dir / 'orders_m2.parquet').as_posix()}' (FORMAT PARQUET)")

print("=== M2: BY DAYPART (SINCE LAUNCH, DELIVERED) ===")
print(by_daypart.to_string(index=False))
print("\n=== M2: NIGHT MARGIN BY CITY (MOST NEGATIVE FIRST) ===")
print(by_city_night.to_string(index=False))
print("\n=== ZERO-ORDER NIGHT STORE COST AUDIT ===")
print(zero_order_nights.to_string(index=False))