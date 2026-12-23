from pathlib import Path
import numpy as np
import pandas as pd
import duckdb
from scipy import stats

out_dir = Path("report/m4")
out_dir.mkdir(parents=True, exist_ok=True)

con = duckdb.connect()
con.execute("CREATE OR REPLACE VIEW orders_m2 AS SELECT * FROM read_parquet('report/m2/orders_m2.parquet')")
con.execute("CREATE OR REPLACE VIEW exp_assign AS SELECT * FROM read_parquet('data/cleaned/experiment_assignment.parquet')")

launch_ts = "TIMESTAMP '2026-09-28 00:00:00'"

user_df = con.execute(f"""
WITH night_orders AS (
    SELECT
        TRIM(customer_id) AS customer_id,
        COUNT(*) AS night_orders_cnt,
        SUM(COALESCE(gmv, 0)) AS night_gmv,
        SUM(COALESCE(contribution_margin_inr, 0)) AS night_cm_inr
    FROM orders_m2
    WHERE TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3
    GROUP BY 1
),
any_orders AS (
    SELECT DISTINCT TRIM(customer_id) AS customer_id
    FROM orders_m2
    WHERE created_at_ist >= {launch_ts}
)
SELECT
    TRIM(ea.customer_id) AS customer_id,
    LOWER(TRIM(ea.experiment_group)) AS grp,
    CASE WHEN ao.customer_id IS NOT NULL THEN 1 ELSE 0 END AS converted_any,
    CASE WHEN COALESCE(no.night_orders_cnt, 0) > 0 THEN 1 ELSE 0 END AS converted_night,
    COALESCE(no.night_orders_cnt, 0) AS night_orders_cnt,
    COALESCE(no.night_gmv, 0.0) AS night_gmv,
    COALESCE(no.night_cm_inr, 0.0) AS night_cm_inr
FROM exp_assign ea
LEFT JOIN night_orders no ON TRIM(ea.customer_id) = no.customer_id
LEFT JOIN any_orders ao ON TRIM(ea.customer_id) = ao.customer_id
WHERE LOWER(TRIM(ea.experiment_group)) IN ('free_delivery', 'control')
""").fetchdf()

treat = user_df[user_df["grp"] == "free_delivery"]
ctrl = user_df[user_df["grp"] == "control"]

# 1. Sample Ratio Mismatch (SRM) check
n_t, n_c = len(treat), len(ctrl)
n_tot = n_t + n_c
chi2_srm, p_srm = stats.chisquare([n_t, n_c], f_exp=[n_tot / 2, n_tot / 2])

def compare_metric(col, label):
    a = treat[col].to_numpy(dtype=float)
    b = ctrl[col].to_numpy(dtype=float)
    mean_t, mean_c = a.mean(), b.mean()
    diff = mean_t - mean_c
    pct_lift = (diff / mean_c * 100.0) if mean_c != 0 else np.nan
    se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    ci_low, ci_high = diff - 1.96 * se, diff + 1.96 * se
    t_stat, p_val = stats.ttest_ind(a, b, equal_var=False)
    return {
        "metric": label,
        "free_delivery": round(mean_t, 4),
        "control": round(mean_c, 4),
        "diff": round(diff, 4),
        "pct_lift": round(pct_lift, 2),
        "ci95_low": round(ci_low, 4),
        "ci95_high": round(ci_high, 4),
        "p_value": float(f"{p_val:.6g}"),
    }

metrics_df = pd.DataFrame([
    compare_metric("converted_any", "conversion_any_order"),
    compare_metric("converted_night", "conversion_night_order"),
    compare_metric("night_orders_cnt", "night_orders_per_user"),
    compare_metric("night_gmv", "night_gmv_per_user"),
    compare_metric("night_cm_inr", "night_cm_per_user"),
])

# AOV on night buyers only (conditional on >= 1 night order)
t_aov = treat.loc[treat["night_orders_cnt"] > 0, "night_gmv"] / treat.loc[treat["night_orders_cnt"] > 0, "night_orders_cnt"]
c_aov = ctrl.loc[ctrl["night_orders_cnt"] > 0, "night_gmv"] / ctrl.loc[ctrl["night_orders_cnt"] > 0, "night_orders_cnt"]
aov_diff = t_aov.mean() - c_aov.mean()
aov_se = np.sqrt(t_aov.var(ddof=1) / len(t_aov) + c_aov.var(ddof=1) / len(c_aov))
_, aov_p = stats.ttest_ind(t_aov, c_aov, equal_var=False)
metrics_df = pd.concat([metrics_df, pd.DataFrame([{
    "metric": "night_aov_per_buyer",
    "free_delivery": round(t_aov.mean(), 2),
    "control": round(c_aov.mean(), 2),
    "diff": round(aov_diff, 2),
    "pct_lift": round(aov_diff / c_aov.mean() * 100.0, 2),
    "ci95_low": round(aov_diff - 1.96 * aov_se, 2),
    "ci95_high": round(aov_diff + 1.96 * aov_se, 2),
    "p_value": float(f"{aov_p:.6g}"),
}])], ignore_index=True)

# 2. Weekly novelty check (night orders per assigned user by week since launch)
weekly_df = con.execute(f"""
WITH users_grp AS (
    SELECT TRIM(customer_id) AS customer_id, LOWER(TRIM(experiment_group)) AS grp
    FROM exp_assign
    WHERE LOWER(TRIM(experiment_group)) IN ('free_delivery', 'control')
),
grp_n AS (
    SELECT grp, COUNT(*) AS assigned_users FROM users_grp GROUP BY 1
),
night_wk AS (
    SELECT
        DATE_TRUNC('week', CAST(o.created_at_ist AS DATE)) AS week_start,
        ug.grp,
        COUNT(*) AS night_orders,
        SUM(COALESCE(o.contribution_margin_inr, 0)) AS night_cm_inr
    FROM orders_m2 o
    JOIN users_grp ug ON TRIM(o.customer_id) = ug.customer_id
    WHERE TRY_CAST(o.order_hour_ist AS INT) BETWEEN 0 AND 3
    GROUP BY 1, 2
)
SELECT
    CAST(nw.week_start AS DATE) AS week_start,
    nw.grp,
    nw.night_orders,
    ROUND(1.0 * nw.night_orders / gn.assigned_users, 4) AS orders_per_user,
    ROUND(nw.night_cm_inr, 2) AS night_cm_inr
FROM night_wk nw
JOIN grp_n gn ON nw.grp = gn.grp
ORDER BY 1, 2
""").fetchdf()

metrics_df.to_csv(out_dir / "experiment_metrics.csv", index=False)
weekly_df.to_csv(out_dir / "experiment_weekly_novelty.csv", index=False)

srm_line = f"SRM check: free_delivery={n_t:,}, control={n_c:,}, share={n_t/n_tot:.4%}, chi2={chi2_srm:.4f}, p={p_srm:.4g}"
(out_dir / "srm_check.txt").write_text(srm_line + "\n", encoding="utf-8")

print(srm_line)
print("\n=== EXPERIMENT READOUT ===")
print(metrics_df.to_string(index=False))
print("\n=== WEEKLY NOVELTY ===")
print(weekly_df.to_string(index=False))