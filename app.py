from pathlib import Path
import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", layout="wide")
st.title("Zippto Night Owl — Unit Economics & Experiment")

orders_path = Path("report/m2/orders_m2.parquet")
exp_path = Path("data/cleaned/experiment_assignment.parquet")

if not orders_path.exists():
    st.error("Missing report/m2/orders_m2.parquet in the workspace.")
    st.stop()

con = duckdb.connect()
df = con.execute(f"""
    SELECT
        TRIM(city_clean) AS city,
        CASE WHEN TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3 THEN 'Night (00-04)' ELSE 'Day (04-24)' END AS hour_band,
        CAST(DATE_TRUNC('week', CAST(created_at_ist AS DATE)) AS DATE) AS week_start,
        TRIM(store_id) AS store_id,
        TRY_CAST(gmv AS DOUBLE) AS gmv,
        TRY_CAST(contribution_margin_inr AS DOUBLE) AS cm_inr,
        CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END AS on_time_flag,
        TRIM(customer_id) AS customer_id
    FROM read_parquet('{orders_path.as_posix()}')
""").fetchdf()

if exp_path.exists():
    exp = con.execute(f"""
        SELECT TRIM(customer_id) AS customer_id, LOWER(TRIM(experiment_group)) AS grp
        FROM read_parquet('{exp_path.as_posix()}')
    """).fetchdf()
    df = df.merge(exp, on="customer_id", how="left")
else:
    df["grp"] = "unassigned"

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
k6.metric("On-Time %", f"{view['on_time_flag'].mean() * 100:.2f}%" if len(view) else "0%")

st.subheader("Visual Diagnostics (Filter-Reactive)")
if view.empty:
    st.info("No orders match the current filter selection.")
else:
    left, right = st.columns(2)

    with left:
        share_col = "city" if view["city"].nunique() > 1 else "store_id"
        share_df = (
            view.groupby(share_col, as_index=False)["gmv"]
            .count()
            .rename(columns={"gmv": "orders"})
            .sort_values("orders", ascending=False)
        )
        fig_pie = px.pie(
            share_df,
            names=share_col,
            values="orders",
            hole=0.4,
            title=f"Order Share by {'City' if share_col == 'city' else 'Store'}",
        )
        fig_pie.update_traces(textposition="inside", textinfo="percent+label")
        fig_pie.update_layout(margin=dict(t=40, b=20, l=20, r=20), height=360)
        st.plotly_chart(fig_pie, width="stretch")

    with right:
        city_cm = (
            view.groupby("city", as_index=False)
            .agg(orders=("gmv", "count"), cm_sum=("cm_inr", "sum"))
        )
        city_cm["cm_per_order"] = city_cm["cm_sum"] / city_cm["orders"].clip(lower=1)
        city_cm = city_cm.sort_values("cm_per_order")
        fig_cm = px.bar(
            city_cm,
            x="cm_per_order",
            y="city",
            orientation="h",
            title="Weighted CM / Order by City (INR)",
            labels={"cm_per_order": "CM / Order (INR)", "city": "City"},
        )
        fig_cm.add_vline(x=0, line_dash="dash")
        fig_cm.update_layout(margin=dict(t=40, b=20, l=20, r=20), height=360)
        st.plotly_chart(fig_cm, width="stretch")

    exp_col, band_col = st.columns(2)

    with exp_col:
        exp_summary = (
            view.groupby("grp", as_index=False)
            .agg(
                orders=("gmv", "count"),
                users=("customer_id", "nunique"),
                cm_per_order=("cm_inr", "mean"),
            )
        )
        exp_summary["orders_per_user"] = exp_summary["orders"] / exp_summary["users"].clip(lower=1)
        fig_exp = px.bar(
            exp_summary,
            x="grp",
            y="orders_per_user",
            hover_data=["orders", "users", "cm_per_order"],
            title="Orders per User by Experiment Group",
            labels={"grp": "Experiment Group", "orders_per_user": "Orders / User"},
        )
        fig_exp.update_layout(margin=dict(t=40, b=20, l=20, r=20), height=340)
        st.plotly_chart(fig_exp, width="stretch")

    with band_col:
        band_summary = (
            view.groupby("hour_band", as_index=False)
            .agg(
                aov=("gmv", "mean"),
                cm_per_order=("cm_inr", "mean"),
                on_time_pct=("on_time_flag", lambda s: s.mean() * 100),
            )
            .melt(id_vars="hour_band", var_name="metric", value_name="value")
        )
        fig_band = px.bar(
            band_summary,
            x="metric",
            y="value",
            color="hour_band",
            barmode="group",
            title="Day vs. Night Comparison (AOV, CM/Order, On-Time %)",
            labels={"metric": "Metric", "value": "Value", "hour_band": "Hour Band"},
        )
        fig_band.update_layout(margin=dict(t=40, b=20, l=20, r=20), height=340)
        st.plotly_chart(fig_band, width="stretch")

st.subheader("Drill-Down by City & Store")
drill = (
    view.groupby(["city", "store_id", "hour_band"], as_index=False)
    .agg(
        orders=("gmv", "count"),
        gmv=("gmv", "sum"),
        cm_per_order=("cm_inr", "mean"),
        on_time_pct=("on_time_flag", lambda s: s.mean() * 100),
    )
    .sort_values("orders", ascending=False)
)
st.dataframe(drill, width="stretch")