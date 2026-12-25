# 🌙 Zippto Night Owl: Unit Economics, Experiment Readout & Growth Strategy

[![Live Dashboard](https://img.shields.io/badge/Streamlit-Live_Dashboard-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://zippto-night-owl-analysis-03.streamlit.app/)
[![Final Report](https://img.shields.io/badge/Google_Drive-Final_Report_PDF-4285F4?style=for-the-badge&logo=googledrive&logoColor=white)](https://drive.google.com/file/d/172Bu2-UKSEI65mLmX1VjS-Y7487lcKbN/view?usp=drive_link)
 
**Scope:** 16-week operational audit, post-launch Night Owl (`00:00–04:00` IST) unit economics, A/B free-delivery experiment readout, and CFO capital allocation memo.

---

## 📌 Executive Summary & CFO Decision

> **Recommendation:** **Pause or cap Night Owl expansion** in high-loss cities (**Hyderabad** and **Gurugram**) and discontinue blanket free-delivery subsidies. Reallocate promotional budget toward a **₹599 minimum-basket threshold** in **Bengaluru**, which operates within ₹2 of contribution-margin break-even.

* **Structural Margin Gap:** Night Owl loses **-₹21.52 / order** (`-₹631,513` cumulative contribution loss across `29,343` night orders) vs. **+₹97.17 / order** during Day operations (`144,383` orders), driven by lower basket size (`₹475.08` vs. `₹575.30`), higher rider payouts (`₹58.00` vs. `₹34.81`), and allocated fixed dark-store overhead (`₹2,300/store-night`).
* **Stronger SLA, Weaker Economics:** Night on-time delivery hits **80.31%** vs. **66.58%** during the day (+13.73 pp), proving that unit losses stem from fixed overhead and small subsidized baskets rather than fulfillment speed.
* **Experiment Subsidy Drag:** `free_delivery` lifts night orders per assigned user by **+14.85%** (`0.7467` vs. `0.6501` in `control`), but waiving delivery fees on `₹475` average orders alongside a **3.71% night GMV refund rate** (vs. `1.66%` day) erodes net margin.

---

## 📊 Key Metrics Comparison (Post-Launch)

| Metric | Day (`04:00–24:00` IST) | Night Owl (`00:00–04:00` IST) | Variance / Takeaway |
| :--- | :---: | :---: | :--- |
| **Delivered Orders** | `144,383` | `29,343` | **16.89%** night share (`173,726` total) |
| **Average Order Value (AOV)** | `₹575.30` | `₹475.08` | **-₹100.22** smaller night baskets |
| **On-Time Delivery %** | `66.58%` | `80.31%` | **+13.73 pp** faster night fulfillment |
| **Contribution Margin / Order** | **`+₹97.17`** | **`-₹21.52`** | **-₹118.69** per-order margin gap |
| **GMV Refund Rate** | `1.66%` | `3.71%` | **2.23×** higher refund rate at night |
| **Night Customer Repeat Rate** | — | `85.72%` | Customers placing `>= 2` night orders |

### 🏙️ Night Owl City Unit Economics (Worst to Best)

| City | Night Orders | Night CM / Order | Strategic Action |
| :--- | :---: | :---: | :--- |
| **Hyderabad** | `5,061` | **`-₹52.14`** | Pause / cap low-density dark stores (`-₹263.9k` loss) |
| **Gurugram** | `5,239` | **`-₹50.65`** | Pause / cap low-density dark stores (`-₹265.4k` loss) |
| **Mumbai** | `8,973` | **`-₹9.41`** | Consolidate overlapping night store coverage |
| **Bengaluru** | `10,070` | **`-₹1.77`** | Retain & pilot `₹599` minimum-basket free delivery |

---

## 🖥️ Executive Dashboard (`app.py`)

Live at **[zippto-night-owl-analysis-03.streamlit.app](https://zippto-night-owl-analysis-03.streamlit.app/)** — built with DuckDB, Pandas, and Plotly:
* **Sidebar Executive Presets & Slice Filters:** One-click views (*All Post-Launch Orders*, *Night Owl Only*, *High-Loss Cities*, *Bengaluru Break-Even Check*) plus multi-select filters by City, Hour Band, Week, and Experiment Group.
* **4 Interactive Analytical Tabs:**
  1. **City & Margin Matrix:** Three-tier semantic horizontal bar (`Profitable`, `Near Break-Even`, `Structural Loss`) + filter-reactive donut switching from City to Dark Store.
  2. **Unit Economics Bridge:** Dynamic per-order Contribution Margin Waterfall + 24-hour margin profile (`00:00–23:59` IST).
  3. **A/B Experiment & Trends:** Cohort `orders_per_user` comparison (`control`, `free_delivery`, `unassigned`) + weekly CM/order trajectory.
  4. **Store Drill-Down & Export:** Formatted store-level P&L table with one-click CSV download.

---

## 🧹 Data Hygiene & Reconciliation Summary

* **Deduplication:** Reconciled `340,249` raw rows (`raw_orders`) into `336,547` unique `order_id` records (`orders_clean`), removing **3,702 duplicate rows** and verifying zero null `rider_cost_inr` joins across `316,981` total delivered orders.
* **Normalization:** Standardized city aliases (`blr` / `bangalore` → `Bengaluru`, `hyd` → `Hyderabad`, `gurgaon` → `Gurugram`), converted UTC timestamps (`%Z` / `+00:00`) to `created_at_ist`, and enforced `TRY_CAST` numeric typing.
* **Risk & Anomaly Controls:** Excluded `8,661` `CANCELLED` rows carrying `₹4.84M` in positive raw GMV from revenue/refund denominators and disclosed `16` zero-order store-nights (`₹36,800` unallocated fixed overhead).

---

## 📂 Repository Structure
```text
zippto-night-owl-analysis/
├── app.py                                      # Streamlit Executive Studio (presets, KPIs, waterfall, tabs, CSV export)
├── requirements.txt                            # Cloud deployment dependencies
├── data/
│   └── cleaned/
│       └── experiment_assignment.parquet       # Cleaned A/B experiment assignment table
├── src/
│   ├── profile_data.py                         # Initial raw schema and anomaly profiling
│   ├── 01_data_cleaning.py                     # M1 deduplication, IST timestamp & city normalization
│   ├── 02_unit_economics.py                    # M2 contribution margin & store-night overhead modeling
│   ├── 03_questions_m3.py                      # M3 automated verification for all 12 business questions
│   └── 04_experiment_readout.py                # M4 A/B lift, SRM check, and weekly novelty analysis
├── sql/
│   └── 03_m3_questions.sql                     # Reproducible DuckDB SQL queries (Q1–Q12)
└── report/
    ├── cfo_memo.md                             # 1-page executive CFO memo & recommendations
    ├── ai_judgment.md                          # M7 human ownership & AI verification log
    ├── data_quality_audit.md                   # Raw-to-clean reconciliation & anomaly log
    ├── hour_by_source_ist.csv                  # Hourly distribution check across sources
    ├── raw_profile.txt                         # Raw dataset profiling summary
    ├── m2/
    │   ├── orders_m2.parquet                   # Curated unit-economics dataset powering app.py
    │   ├── margin_by_daypart.csv               # Day vs. Night unit-economics summary
    │   ├── night_margin_by_city.csv            # City-level Night Owl margin breakdown
    │   └── zero_order_store_nights.csv         # Idle store-nights unallocated overhead log
    ├── m3/
    │   ├── answers_12_questions.md             # Verified answers to all 12 business questions
    │   └── answers_12_questions.csv            # Tabular Q1–Q12 verification output
    └── m4/
        ├── experiment_metrics.csv              # Control vs. free_delivery cohort metrics
        ├── experiment_weekly_novelty.csv       # Week-over-week novelty decay readout
        └── srm_check.txt                       # Sample Ratio Mismatch validation log
