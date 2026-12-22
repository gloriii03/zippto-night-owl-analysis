# M3 — 12 Business Questions & Audit Queries

## Q1

|   delivered_orders_16w |
|-----------------------:|
|                 316981 |

```sql
SELECT COUNT(*) AS delivered_orders_16w
        FROM orders_clean
        WHERE status = 'DELIVERED'
```

## Q2

| city      |   gross_gmv |   refund_gmv |     net_gmv |
|:----------|------------:|-------------:|------------:|
| Bengaluru | 3.27689e+07 |      -649040 | 3.21199e+07 |
| Mumbai    | 2.97502e+07 |      -589165 | 2.9161e+07  |
| Gurugram  | 1.73517e+07 |      -337753 | 1.70139e+07 |
| Hyderabad | 1.7133e+07  |      -320039 | 1.6813e+07  |

```sql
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
            WHERE created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
              AND (status = 'DELIVERED' OR status LIKE '%REFUND%' OR gmv < 0)
        )
        SELECT city,
               ROUND(SUM(CASE WHEN gmv >= 0 THEN gmv ELSE 0 END), 2) AS gross_gmv,
               ROUND(SUM(CASE WHEN gmv < 0 THEN gmv ELSE 0 END), 2) AS refund_gmv,
               ROUND(SUM(gmv), 2) AS net_gmv
        FROM base
        GROUP BY 1
        ORDER BY net_gmv DESC
```

## Q3

|   night_orders |   total_delivered_since_launch |   night_share_pct |
|---------------:|-------------------------------:|------------------:|
|          29343 |                         173726 |             16.89 |

```sql
SELECT
            COUNT(*) FILTER (WHERE TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3) AS night_orders,
            COUNT(*) AS total_delivered_since_launch,
            ROUND(100.0 * COUNT(*) FILTER (WHERE TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3) / COUNT(*), 2) AS night_share_pct
        FROM orders_clean
        WHERE status = 'DELIVERED' AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
```

## Q4

| period   |   aov_gmv |
|:---------|----------:|
| Day      |    575.3  |
| Night    |    475.08 |

```sql
SELECT
            CASE WHEN TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
            ROUND(AVG(gmv), 2) AS aov_gmv
        FROM orders_clean
        WHERE status = 'DELIVERED' AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
        GROUP BY 1
        ORDER BY 1
```

## Q5

| period   |   on_time_orders |   rated_orders |   on_time_pct |
|:---------|-----------------:|---------------:|--------------:|
| Day      |            96136 |         144383 |         66.58 |
| Night    |            23566 |          29343 |         80.31 |

```sql
SELECT
            CASE WHEN TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
            COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes) AS on_time_orders,
            COUNT(*) FILTER (WHERE delivered_minutes IS NOT NULL AND promised_minutes IS NOT NULL) AS rated_orders,
            ROUND(100.0 * COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes)
                  / NULLIF(COUNT(*) FILTER (WHERE delivered_minutes IS NOT NULL AND promised_minutes IS NOT NULL), 0), 2) AS on_time_pct
        FROM orders_clean
        WHERE status = 'DELIVERED' AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
        GROUP BY 1
        ORDER BY 1
```

## Q6

| period   |   orders_cnt |   cm_per_order |
|:---------|-------------:|---------------:|
| Day      |       144383 |          97.17 |
| Night    |        29343 |         -21.52 |

```sql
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
            WHERE status = 'DELIVERED' AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
        ),
        joined AS (
            SELECT
                o.period,
                (0.22 * (o.gmv - o.discount) + o.delivery_fee)
                  - COALESCE(TRY_CAST(rc.rider_cost_per_order AS DOUBLE), 0.0)
                  - 7.0
                  - CASE WHEN o.period = 'Night' THEN COALESCE(g.cost_per_night_order_inr, 0) ELSE 0 END AS cm_inr
            FROM o
            LEFT JOIN rider_cost rc ON o.hr = TRY_CAST(rc.hour AS INT)
            LEFT JOIN store_night_grid g ON o.period = 'Night' AND o.store_id = g.store_id AND o.d = g.night_date
        )
        SELECT period, COUNT(*) AS orders_cnt, ROUND(AVG(cm_inr), 2) AS cm_per_order
        FROM joined
        GROUP BY 1
        ORDER BY 1
```

## Q7

| city      |   night_orders |   cm_per_night_order |
|:----------|---------------:|---------------------:|
| Hyderabad |           5061 |               -52.14 |
| Gurugram  |           5239 |               -50.65 |
| Mumbai    |           8973 |                -9.41 |
| Bengaluru |          10070 |                -1.77 |

```sql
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
              AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
              AND TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3
        ),
        joined AS (
            SELECT
                COALESCE(g.city_clean, 'Unknown') AS city,
                (0.22 * (o.gmv - o.discount) + o.delivery_fee)
                  - COALESCE(TRY_CAST(rc.rider_cost_per_order AS DOUBLE), 0.0)
                  - 7.0
                  - COALESCE(g.cost_per_night_order_inr, 0) AS cm_inr
            FROM o
            LEFT JOIN rider_cost rc ON o.hr = TRY_CAST(rc.hour AS INT)
            LEFT JOIN store_night_grid g ON o.store_id = g.store_id AND o.d = g.night_date
        )
        SELECT city, COUNT(*) AS night_orders, ROUND(AVG(cm_inr), 2) AS cm_per_night_order
        FROM joined
        GROUP BY 1
        ORDER BY cm_per_night_order ASC
```

## Q8

|   night_customers |   repeat_customers |   night_repeat_rate_pct |
|------------------:|-------------------:|------------------------:|
|              8968 |               7687 |                   85.72 |

```sql
WITH cust_night AS (
            SELECT customer_id, COUNT(*) AS night_orders
            FROM orders_clean
            WHERE status = 'DELIVERED'
              AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
              AND TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3
            GROUP BY 1
        )
        SELECT
            COUNT(*) AS night_customers,
            COUNT(*) FILTER (WHERE night_orders >= 2) AS repeat_customers,
            ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / NULLIF(COUNT(*), 0), 2) AS night_repeat_rate_pct
        FROM cust_night
```

## Q9

| period   |     refunded_gmv |   gross_gmv |   refund_rate_pct |
|:---------|-----------------:|------------:|------------------:|
| Day      |      1.37888e+06 | 8.30637e+07 |              1.66 |
| Night    | 517113           | 1.39402e+07 |              3.71 |

```sql
WITH base AS (
            SELECT
                CASE WHEN TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
                COALESCE(gmv, 0) AS gmv,
                status
            FROM orders_clean
            WHERE created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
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
```

## Q10

|   raw_rows |   distinct_order_ids |   removed_duplicate_order_id_rows |
|-----------:|---------------------:|----------------------------------:|
|     340249 |               336547 |                              3702 |

```sql
SELECT
            COUNT(*) AS raw_rows,
            COUNT(DISTINCT TRIM(order_id)) AS distinct_order_ids,
            COUNT(*) - COUNT(DISTINCT TRIM(order_id)) AS removed_duplicate_order_id_rows
        FROM raw_orders
```

## Q11

|   raw_utc_rows |
|---------------:|
|         102224 |

```sql
SELECT COUNT(*) AS raw_utc_rows
        FROM raw_orders
        WHERE TRIM(COALESCE(created_at, '')) LIKE '%Z'
           OR REGEXP_MATCHES(TRIM(COALESCE(created_at, '')), '\+00:00$')
```

## Q12

|   free_delivery_per_user |   control_per_user |   pct_lift |
|-------------------------:|-------------------:|-----------:|
|                   0.7467 |             0.6501 |      14.85 |

```sql
WITH night_counts AS (
            SELECT customer_id, COUNT(*) AS night_orders
            FROM orders_clean
            WHERE status = 'DELIVERED'
              AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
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
```
