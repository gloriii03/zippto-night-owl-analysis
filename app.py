from pathlib import Path
import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="Zippto Night Owl | Unit Economics & Experiment Studio",
    page_icon="🌙",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- Executive Theme & Custom Styling ---
st.markdown(
    """
    <style>
        .block-container {
            padding-top: 1.3rem;
            padding-bottom: 2.5rem;
            max-width: 1400px;
        }
        .hero-header {
            background: linear-gradient(135deg, #090d16 0%, #172033 55%, #1e1b4b 100%);
            border: 1px solid rgba(148, 163, 184, 0.22);
            border-radius: 16px;
            padding: 1.4rem 1.75rem;
            margin-bottom: 1.15rem;
            color: #f8fafc;
            box-shadow: 0 10px 25px -5px rgba(15, 23, 42, 0.2);
        }
        .hero-badge {
            display: inline-block;
            background: rgba(99, 102, 241, 0.22);
            color: #c7d2fe;
            border: 1px solid rgba(129, 140, 248, 0.4);
            border-radius: 999px;
            padding: 0.18rem 0.7rem;
            font-size: 0.74rem;
            font-weight: 600;
            letter-spacing: 0.04em;
            text-transform: uppercase;
            margin-bottom: 0.5rem;
        }
        .hero-header h1 {
            margin: 0;
            font-size: 1.75rem;
            font-weight: 750;
            letter-spacing: -0.02em;
            color: #ffffff;
        }
        .hero-header p {
            margin: 0.35rem 0 0;
            font-size: 0.94rem;
            color: #cbd5e1;
        }
        .callout-strip {
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            border-left: 4px solid #4f46e5;
            border-radius: 10px;
            padding: 0.75rem 1rem;
            margin-bottom: 1.1rem;
            font-size: 0.88rem;
            color: #1e293b;
        }
        .kpi-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-top: 4px solid #4f46e5;
            border-radius: 12px;
            padding: 0.9rem 1rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
            height: 100%;
        }
        .kpi-card.pos { border-top-color: #059669; }
        .kpi-card.neg { border-top-color: #e11d48; }
        .kpi-card.warn { border-top-color: #d97706; }
        .kpi-title {
            font-size: 0.74rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #64748b;
        }
        .kpi-val {
            font-size: 1.42rem;
            font-weight: 800;
            color: #0f172a;
            margin: 0.2rem 0;
            line-height: 1.2;
        }
        .kpi-delta {
            font-size: 0.78rem;
            font-weight: 500;
            color: #475569;
        }
        .kpi-delta.pos { color: #059669; font-weight: 600; }
        .kpi-delta.neg { color: #e11d48; font-weight: 600; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="hero-header">
        <div class="hero-badge">CFO Decision &amp; Unit Economics Studio</div>
        <h1>Zippto Night Owl (00:00–04:00 IST) — Operations &amp; A/B Readout</h1>
        <p>Interactive store-level margin diagnostics, city capital allocation, and free-delivery experiment evaluation</p>
    </div>
    """,
    unsafe_allow_html=True,
)

orders_path = Path("report/m2/orders_m2.parquet")
exp_path = Path("data/cleaned/experiment_assignment.parquet")

if not orders_path.exists():
    st.error("Missing report/m2/orders_m2.parquet in the workspace.")
    st.stop()


@st.cache_data(show_spinner="Querying DuckDB analytics layer...")
def load_data(orders_file: str, exp_file: str) -> pd.DataFrame:
    con = duckdb.connect()
    cols_df = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{orders_file}')").fetchdf()
    available_cols = set(cols_df["column_name"].str.lower().tolist())

    discount_expr = "COALESCE(TRY_CAST(discount AS DOUBLE), 0.0)" if "discount" in available_cols else "0.0"
    delivery_expr = "COALESCE(TRY_CAST(delivery_fee AS DOUBLE), 0.0)" if "delivery_fee" in available_cols else "0.0"
    rider_expr = "COALESCE(TRY_CAST(rider_cost_inr AS DOUBLE), 0.0)" if "rider_cost_inr" in available_cols else "0.0"
    overhead_expr = (
        "COALESCE(TRY_CAST(night_overhead_inr AS DOUBLE), 0.0)"
        if "night_overhead_inr" in available_cols
        else ("COALESCE(TRY_CAST(cost_per_night_order_inr AS DOUBLE), 0.0)" if "cost_per_night_order_inr" in available_cols else "0.0")
    )

    df = con.execute(f"""
        SELECT
            CASE LOWER(TRIM(city_clean))
                WHEN 'blr' THEN 'Bengaluru'
                WHEN 'bangalore' THEN 'Bengaluru'
                WHEN 'bengaluru' THEN 'Bengaluru'
                WHEN 'hyd' THEN 'Hyderabad'
                WHEN 'hyderabad' THEN 'Hyderabad'
                WHEN 'gurgaon' THEN 'Gurugram'
                WHEN 'gurugram' THEN 'Gurugram'
                WHEN 'mumbai' THEN 'Mumbai'
                ELSE UPPER(SUBSTR(TRIM(city_clean), 1, 1)) || LOWER(SUBSTR(TRIM(city_clean), 2))
            END AS city,
            CASE WHEN TRY_CAST(order_hour_ist AS INT) BETWEEN 0 AND 3 THEN 'Night (00-04)' ELSE 'Day (04-24)' END AS hour_band,
            TRY_CAST(order_hour_ist AS INT) AS order_hour,
            CAST(DATE_TRUNC('week', CAST(created_at_ist AS DATE)) AS DATE) AS week_start,
            TRIM(store_id) AS store_id,
            TRY_CAST(gmv AS DOUBLE) AS gmv,
            {discount_expr} AS discount,
            {delivery_expr} AS delivery_fee,
            {rider_expr} AS rider_cost,
            {overhead_expr} AS night_overhead,
            TRY_CAST(contribution_margin_inr AS DOUBLE) AS cm_inr,
            CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END AS on_time_flag,
            TRIM(customer_id) AS customer_id
        FROM read_parquet('{orders_file}')
    """).fetchdf()

    if Path(exp_file).exists():
        exp = con.execute(f"""
            SELECT TRIM(customer_id) AS customer_id, LOWER(TRIM(experiment_group)) AS grp
            FROM read_parquet('{exp_file}')
        """).fetchdf()
        df = df.merge(exp, on="customer_id", how="left")
    else:
        df["grp"] = "unassigned"

    df["grp"] = df["grp"].fillna("unassigned")
    return df


df = load_data(orders_path.as_posix(), exp_path.as_posix())

# --- Sidebar Controls & Quick Presets ---
with st.sidebar:
    st.markdown("### Executive Presets")
    preset = st.radio(
        "Quick Focus View",
        [
            "All Post-Launch Orders",
            "Night Owl Only (00:00–04:00)",
            "High-Loss Cities (Hyd + Ggn)",
            "Bengaluru Break-Even Check",
        ],
        index=0,
    )

    st.divider()
    st.markdown("### Custom Slice Filters")
    default_cities = []
    default_bands = []
    if preset == "Night Owl Only (00:00–04:00)":
        default_bands = ["Night (00-04)"]
    elif preset == "High-Loss Cities (Hyd + Ggn)":
        default_cities = [c for c in ["Hyderabad", "Gurugram"] if c in df["city"].unique()]
        default_bands = ["Night (00-04)"]
    elif preset == "Bengaluru Break-Even Check":
        default_cities = [c for c in ["Bengaluru"] if c in df["city"].unique()]
        default_bands = ["Night (00-04)"]

    city_sel = st.multiselect("City", sorted(df["city"].dropna().unique()), default=default_cities)
    band_sel = st.multiselect("Hour Band", sorted(df["hour_band"].dropna().unique()), default=default_bands)
    week_sel = st.multiselect("Week Start", sorted(df["week_start"].dropna().astype(str).unique()))
    grp_sel = st.multiselect("Experiment Group", sorted(df["grp"].dropna().unique()))

view = df.copy()
if city_sel:
    view = view[view["city"].isin(city_sel)]
if band_sel:
    view = view[view["hour_band"].isin(band_sel)]
if week_sel:
    view = view[view["week_start"].astype(str).isin(week_sel)]
if grp_sel:
    view = view[view["grp"].isin(grp_sel)]

# --- Dynamic Executive Callout ---
orders_cnt = len(view)
gmv_sum = view["gmv"].sum() if orders_cnt else 0.0
aov_val = view["gmv"].mean() if orders_cnt else 0.0
cm_val = view["cm_inr"].mean() if orders_cnt else 0.0
total_cm = view["cm_inr"].sum() if orders_cnt else 0.0
ot_val = view["on_time_flag"].mean() * 100.0 if orders_cnt else 0.0

repeat_df = view.groupby("customer_id")["gmv"].count()
repeat_rate = (repeat_df[repeat_df >= 2].count() / repeat_df.count() * 100.0) if len(repeat_df) else 0.0

margin_status = "margin-positive" if cm_val >= 0 else "margin-negative"
st.markdown(
    f'<div class="callout-strip">'
    f'<strong>Live Slice Readout:</strong> Across <strong>{orders_cnt:,}</strong> delivered orders '
    f'(<strong>₹{gmv_sum:,.0f}</strong> GMV), unit economics are <strong>{margin_status}</strong> at '
    f'<strong>₹{cm_val:,.2f}/order</strong> (net contribution: <strong>₹{total_cm:,.0f}</strong>) with '
    f'<strong>{ot_val:.2f}%</strong> on-time SLA delivery.'
    f'</div>',
    unsafe_allow_html=True,
)


def kpi_card(title: str, value: str, delta: str, tone: str = "") -> str:
    card_cls = f"kpi-card {tone}".strip()
    delta_cls = f"kpi-delta {tone}".strip()
    return (
        f'<div class="{card_cls}">'
        f'<div class="kpi-title">{title}</div>'
        f'<div class="kpi-val">{value}</div>'
        f'<div class="{delta_cls}">{delta}</div>'
        f'</div>'
    )


cm_tone = "pos" if cm_val >= 0 else "neg"
ot_tone = "pos" if ot_val >= 75 else ("warn" if ot_val >= 65 else "neg")

k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.markdown(kpi_card("Delivered Orders", f"{orders_cnt:,}", f"{view['store_id'].nunique()} active dark stores"), unsafe_allow_html=True)
k2.markdown(kpi_card("Gross GMV", f"₹{gmv_sum:,.0f}", "Delivered merchandise value"), unsafe_allow_html=True)
k3.markdown(kpi_card("Avg Order Value", f"₹{aov_val:,.2f}", "Benchmark: ₹575.30 Day"), unsafe_allow_html=True)
k4.markdown(kpi_card("CM / Order", f"₹{cm_val:,.2f}", f"Total: ₹{total_cm:,.0f}", cm_tone), unsafe_allow_html=True)
k5.markdown(kpi_card("Repeat Rate", f"{repeat_rate:.2f}%", "Customers with ≥2 orders", "warn"), unsafe_allow_html=True)
k6.markdown(kpi_card("On-Time SLA %", f"{ot_val:.2f}%", "Delivered ≤ promised mins", ot_tone), unsafe_allow_html=True)

st.write("")

if view.empty:
    st.info("No orders match the current filter selection. Try resetting filters in the sidebar.")
    st.stop()

PALETTE_BAND = {"Day (04-24)": "#0d9488", "Night (00-04)": "#4f46e5"}
PALETTE_GRP = {"control": "#64748b", "free_delivery": "#059669", "unassigned": "#d97706"}

tab_overview, tab_bridge, tab_exp, tab_stores = st.tabs([
    "1. City & Margin Matrix",
    "2. Unit Economics Bridge",
    "3. A/B Experiment & Trends",
    "4. Store Drill-Down & Export",
])

with tab_overview:
    col_l, col_r = st.columns([1.15, 1])

    with col_l:
        city_cm = (
            view.groupby("city", as_index=False)
            .agg(
                orders=("gmv", "count"),
                aov=("gmv", "mean"),
                cm_sum=("cm_inr", "sum"),
                on_time_pct=("on_time_flag", lambda s: s.mean() * 100),
            )
        )
        city_cm["cm_per_order"] = city_cm["cm_sum"] / city_cm["orders"].clip(lower=1)
        city_cm["regime"] = city_cm["cm_per_order"].apply(
            lambda x: "Profitable (≥ ₹0)" if x >= 0 else ("Near Break-Even (> -₹10)" if x > -10 else "Structural Loss (≤ -₹10)")
        )
        city_cm = city_cm.sort_values("cm_per_order")

        fig_city = px.bar(
            city_cm,
            x="cm_per_order",
            y="city",
            orientation="h",
            color="regime",
            color_discrete_map={
                "Profitable (≥ ₹0)": "#059669",
                "Near Break-Even (> -₹10)": "#d97706",
                "Structural Loss (≤ -₹10)": "#e11d48",
            },
            text=city_cm["cm_per_order"].map(lambda v: f"₹{v:,.2f}"),
            custom_data=["orders", "aov", "on_time_pct"],
            title="Contribution Margin / Order by City (INR)",
            labels={"cm_per_order": "Contribution Margin / Order (INR)", "city": ""},
        )
        fig_city.add_vline(x=0, line_dash="dash", line_color="#1e293b", line_width=1.5)
        fig_city.update_traces(
            textposition="outside",
            cliponaxis=False,
            hovertemplate=(
                "<b>%{y}</b><br>"
                "CM / Order: ₹%{x:,.2f}<br>"
                "Orders: %{customdata[0]:,}<br>"
                "AOV: ₹%{customdata[1]:,.2f}<br>"
                "On-Time: %{customdata[2]:.1f}%<extra></extra>"
            ),
        )
        fig_city.update_layout(
            template="plotly_white",
            legend_title_text="Margin Tier",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            margin=dict(t=90, b=20, l=10, r=65),
            height=400,
        )
        st.plotly_chart(fig_city, width="stretch")

    with col_r:
        share_col = "city" if view["city"].nunique() > 1 else "store_id"
        share_df = (
            view.groupby(share_col, as_index=False)
            .agg(orders=("gmv", "count"), cm_per_order=("cm_inr", "mean"))
            .sort_values("orders", ascending=False)
        )
        fig_donut = px.pie(
            share_df,
            names=share_col,
            values="orders",
            hole=0.52,
            color_discrete_sequence=["#4f46e5", "#0d9488", "#d97706", "#e11d48", "#0284c7", "#7c3aed"],
            custom_data=["cm_per_order"],
            title=f"Order Share by {'City' if share_col == 'city' else 'Dark Store'} (Filter-Reactive)",
        )
        fig_donut.update_traces(
            textposition="inside",
            textinfo="percent+label",
            hovertemplate=(
                "<b>%{label}</b><br>"
                "Orders: %{value:,} (%{percent})<br>"
                "Avg CM/Order: ₹%{customdata[0]:,.2f}<extra></extra>"
            ),
        )
        fig_donut.update_layout(
            template="plotly_white",
            showlegend=False,
            margin=dict(t=55, b=20, l=15, r=15),
            height=400,
            annotations=[
                dict(
                    text=f"<b>{orders_cnt:,}</b><br>Orders",
                    x=0.5,
                    y=0.5,
                    font_size=14,
                    showarrow=False,
                )
            ],
        )
        st.plotly_chart(fig_donut, width="stretch")

with tab_bridge:
    b_left, b_right = st.columns([1.2, 1])

    with b_left:
        gross_margin_proxy = (0.22 * (view["gmv"] - view["discount"]) + view["delivery_fee"]).mean()
        avg_rider = view["rider_cost"].mean()
        avg_pack = 7.0
        avg_overhead = view["night_overhead"].mean()
        residual = cm_val - (gross_margin_proxy - avg_rider - avg_pack - avg_overhead)

        x_labels = ["22% Gross Margin + Fee", "Rider Payout", "Packaging", "Night Store Overhead"]
        y_vals = [gross_margin_proxy, -avg_rider, -avg_pack, -avg_overhead]
        measures = ["relative", "relative", "relative", "relative"]

        if abs(residual) > 0.05:
            x_labels.append("Net Adjustment")
            y_vals.append(residual)
            measures.append("relative")

        x_labels.append("Net CM / Order")
        y_vals.append(cm_val)
        measures.append("total")

        fig_wf = go.Figure(
            go.Waterfall(
                orientation="v",
                measure=measures,
                x=x_labels,
                y=y_vals,
                text=[f"₹{v:+,.2f}" if m == "relative" else f"₹{v:,.2f}" for v, m in zip(y_vals, measures)],
                textposition="outside",
                increasing={"marker": {"color": "#059669"}},
                decreasing={"marker": {"color": "#e11d48"}},
                totals={"marker": {"color": "#1e1b4b"}},
                connector={"line": {"color": "#94a3b8", "dash": "dot"}},
            )
        )
        fig_wf.add_hline(y=0, line_dash="dash", line_color="#475569")
        fig_wf.update_layout(
            template="plotly_white",
            title="Per-Order Contribution Margin Waterfall (Filtered Slice)",
            yaxis_title="INR / Order",
            margin=dict(t=55, b=20, l=15, r=15),
            height=410,
        )
        st.plotly_chart(fig_wf, width="stretch")

    with b_right:
        hourly = (
            view.groupby("order_hour", as_index=False)
            .agg(orders=("gmv", "count"), cm_per_order=("cm_inr", "mean"))
            .sort_values("order_hour")
        )
        hourly["period"] = hourly["order_hour"].apply(
            lambda h: "Night (00-04)" if 0 <= h <= 3 else "Day (04-24)"
        )
        fig_hr = px.bar(
            hourly,
            x="order_hour",
            y="cm_per_order",
            color="period",
            color_discrete_map=PALETTE_BAND,
            hover_data={"orders": ":,"},
            title="Contribution Margin / Order by Hour of Day (IST)",
            labels={"order_hour": "Hour (IST)", "cm_per_order": "CM / Order (INR)", "period": "Band"},
        )
        fig_hr.add_hline(y=0, line_dash="dash", line_color="#334155")
        fig_hr.update_layout(
            template="plotly_white",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            margin=dict(t=65, b=20, l=15, r=15),
            height=410,
        )
        st.plotly_chart(fig_hr, width="stretch")

with tab_exp:
    e_left, e_right = st.columns(2)

    with e_left:
        exp_df = (
            view.groupby("grp", as_index=False)
            .agg(
                orders=("gmv", "count"),
                users=("customer_id", "nunique"),
                aov=("gmv", "mean"),
                cm_per_order=("cm_inr", "mean"),
            )
        )
        exp_df["orders_per_user"] = exp_df["orders"] / exp_df["users"].clip(lower=1)

        fig_exp = px.bar(
            exp_df,
            x="grp",
            y="orders_per_user",
            color="grp",
            color_discrete_map=PALETTE_GRP,
            text=exp_df["orders_per_user"].map(lambda v: f"{v:.4f}"),
            custom_data=["orders", "users", "aov", "cm_per_order"],
            title="Orders per Active User by Experiment Group",
            labels={"grp": "Experiment Cohort", "orders_per_user": "Orders / User"},
        )
        fig_exp.update_traces(
            textposition="outside",
            cliponaxis=False,
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Orders / User: %{y:.4f}<br>"
                "Total Orders: %{customdata[0]:,}<br>"
                "Unique Users: %{customdata[1]:,}<br>"
                "AOV: ₹%{customdata[2]:,.2f}<br>"
                "CM / Order: ₹%{customdata[3]:,.2f}<extra></extra>"
            ),
        )
        fig_exp.update_layout(
            template="plotly_white",
            showlegend=False,
            margin=dict(t=55, b=20, l=15, r=15),
            height=390,
        )
        st.plotly_chart(fig_exp, width="stretch")

    with e_right:
        weekly = (
            view.groupby(["week_start", "hour_band"], as_index=False)
            .agg(cm_per_order=("cm_inr", "mean"), orders=("gmv", "count"))
            .sort_values("week_start")
        )
        fig_wk = px.line(
            weekly,
            x="week_start",
            y="cm_per_order",
            color="hour_band",
            markers=True,
            color_discrete_map=PALETTE_BAND,
            hover_data={"orders": ":,"},
            title="Weekly Contribution Margin / Order Trajectory",
            labels={"week_start": "Week Starting", "cm_per_order": "CM / Order (INR)", "hour_band": "Period"},
        )
        fig_wk.add_hline(y=0, line_dash="dash", line_color="#475569")
        fig_wk.update_layout(
            template="plotly_white",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            margin=dict(t=65, b=20, l=15, r=15),
            height=390,
        )
        st.plotly_chart(fig_wk, width="stretch")

with tab_stores:
    drill = (
        view.groupby(["city", "store_id", "hour_band"], as_index=False)
        .agg(
            orders=("gmv", "count"),
            gmv=("gmv", "sum"),
            aov=("gmv", "mean"),
            cm_per_order=("cm_inr", "mean"),
            total_cm=("cm_inr", "sum"),
            on_time_pct=("on_time_flag", lambda s: s.mean() * 100),
        )
        .sort_values(["cm_per_order", "orders"], ascending=[True, False])
    )
    st.dataframe(
        drill.style.format(
            {
                "orders": "{:,}",
                "gmv": "₹{:,.0f}",
                "aov": "₹{:,.2f}",
                "cm_per_order": "₹{:,.2f}",
                "total_cm": "₹{:,.0f}",
                "on_time_pct": "{:.2f}%",
            }
        ),
        use_container_width=True,
        height=450,
    )
    st.download_button(
        label="Export Store Unit Economics Slice (CSV)",
        data=drill.to_csv(index=False).encode("utf-8"),
        file_name="zippto_night_owl_store_economics.csv",
        mime="text/csv",
    )