# Data Quality Audit (M1)

## Row Reconciliation
- Raw `orders.csv`: **340,249**
- Exact duplicate rows (all columns): **3,702**
- Quarantined duplicate `order_id` rows: **3,702** (remaining: **336,547**)
- Quarantined test orders (`is_test_flag = true`): **900**
- Clean non-test `orders_clean`: **335,647**
- Flagged/quarantined non-test financial/status anomalies: **18,666**

## Cost Sheet Reference
```json
{
  "gross_margin_on_goods": 0.22,
  "packaging_cost_per_order": 7.0,
  "night_store_cost_per_store_per_night_inr": 2300.0,
  "notes": "Net revenue = 22% of (GMV - discount) + delivery fee. Night store cost applies to night-enabled stores for every night (00:00-04:00 IST) since launch, spread over that store-night's orders."
}
```

## City Normalization
  city_raw city_clean  rows_cnt
 Bengaluru  Bengaluru     79443
    Mumbai     Mumbai     72082
  Gurugram   Gurugram     42146
 Hyderabad  hyderabad     41659
    Bombay     Mumbai     15501
    mumbai     Mumbai     15405
bengaluru   Bengaluru     11493
 Bangalore  Bengaluru     11454
       BLR        blr     11361
   Gurgaon   Gurugram      9123
  gurugram   Gurugram      8995
       Hyd        hyd      8946
hyderabad   hyderabad      8939

## Timestamp Handling by Source System
source_system              ts_handling  rows_cnt
          app naive_assumed_ist_verify    236021
   legacy_pos      tz_converted_to_ist    100526

## Status & Negative Value Breakdown (Non-Test)
   status  rows_cnt  neg_gmv_cnt  neg_fee_cnt
DELIVERED    316981          0.0          0.0
 REFUNDED     10005      10005.0          0.0
CANCELLED      8661          0.0          0.0