from pathlib import Path
import duckdb
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", layout="wide")
st.title("Zippto Night Owl — Unit Economics & Experiment")

con = duckdb.connect()
df = con.execute("""
    SELECT
        TRIM(city_clean) AS city,
        CASE WHEN TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3 THEN 'Night (00-04)' ELSE 'Day (04-24)' END AS hour_band,
        CAST(DATE_TRUNC('week', CAST(created_at_ist AS DATE)) AS DATE) AS week_start,
        TRIM(store_id) AS store_id,
        TRY_CAST(gmv AS DOUBLE) AS gmv,
        TRY_CAST(contribution_margin_inr AS DOUBLE) AS cm_inr,
        CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END AS on_time_flag,
        TRIM(customer_id) AS customer_id
    FROM read_parquet('report/m2/orders_m2.parquet')
""").fetchdf()

exp = con.execute("""
    SELECT TRIM(customer_id) AS customer_id, LOWER(TRIM(experiment_group)) AS grp
    FROM read_parquet('data/cleaned/experiment_assignment.parquet')
""").fetchdf()
df = df.merge(exp, on="customer_id", how="left")
df["grp"] = df["grp"].fillna("unassigned")

c1, c2, c3, c4 = st.columns(4)
city_sel = c1.multiselect("City", sorted(df["city"].dropna().unique()))
band_sel = c2.multiselect("Hour band", sorted(df["hour_band"].dropna().unique()))
week_sel = c3.multiselect("Week", sorted(df["week_start"].dropna().astype(str).unique()))
grp_sel = c4.multiselect("Experiment group", sorted(df["grp"].dropna().unique()))

view = df.copy()
if city_sel:
    view = view[view["city"].isin(city_sel)]
if band_sel:
    view = view[view["hour_band"].isin(band_sel)]
if week_sel:
    view = view[view["week_start"].astype(str).isin(week_sel)]
if grp_sel:
    view = view[view["grp"].isin(grp_sel)]

repeat_df = view.groupby("customer_id")["gmv"].count()
repeat_rate = (repeat_df[repeat_df >= 2].count() / repeat_df.count() * 100.0) if len(repeat_df) else 0.0

k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Orders", f"{len(view):,}")
k2.metric("GMV", f"₹{view['gmv'].sum():,.0f}")
k3.metric("AOV", f"₹{view['gmv'].mean():,.2f}" if len(view) else "₹0")
k4.metric("CM / Order", f"₹{view['cm_inr'].mean():,.2f}" if len(view) else "₹0")
k5.metric("Repeat Rate", f"{repeat_rate:.2f}%")
k6.metric("On-Time %", f"{view['on_time_flag'].mean()*100:.2f}%" if len(view) else "0%")

st.subheader("Drill-Down by City & Store")
drill = (
    view.groupby(["city", "store_id", "hour_band"], as_index=False)
    .agg(orders=("gmv", "count"), gmv=("gmv", "sum"), cm_per_order=("cm_inr", "mean"), on_time_pct=("on_time_flag", lambda s: s.mean() * 100))
    .sort_values("orders", ascending=False)
)
st.dataframe(drill, use_container_width=True)
