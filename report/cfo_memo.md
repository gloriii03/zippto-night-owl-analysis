# Executive Memo: Zippto Night Owl Unit Economics & Growth Strategy

**To:** Chief Financial Officer, Zippto  
**From:** Data Analytics Team  
**Date:** December 2026  
**Subject:** Recommendation to Pause Night Owl Expansion & Restructure Unit Economics  

---

## Executive Recommendation
**Do not expand Night Owl (00:00–04:00 IST) to additional dark stores or maintain blanket free-delivery subsidies.** Pause or cap late-night dark store operations in **Hyderabad** and **Gurugram**, where fixed night store overhead and elevated rider payouts drive severe per-order losses. Reallocate night promotional spend toward minimum-basket thresholds (e.g., free delivery only above ₹599) in **Bengaluru**, which operates near break-even.

---

## Core Evidence

1. **Night Operations Are Margin-Negative (-₹21.52/Order vs. +₹97.17/Order Day)**
   * Across 173,726 delivered orders since launch (29,343 night orders; 16.89% volume share), Night Owl generates **-₹631,513** in cumulative contribution margin loss.
   * Lower night AOV (**₹475.08** vs. **₹575.30** day), higher rider payouts (**₹58.00** vs. **₹34.81** day), and allocated fixed dark-store overhead (**₹70.23/order** across ₹2,300/store-night) wipe out the 22% gross product margin.
   * Fulfillment speed is strong (**80.31%** on-time delivery at night vs. **66.58%** day), confirming the issue is structural unit economics rather than operational execution.

2. **Losses Are Concentrated in Hyderabad and Gurugram**
   * **Hyderabad:** **-₹52.14/order** across 5,061 night orders (-₹263.9k total loss; ₹101.80/order store overhead).
   * **Gurugram:** **-₹50.65/order** across 5,239 night orders (-₹265.4k total loss; ₹98.34/order store overhead).
   * **Mumbai:** **-₹9.41/order** across 8,973 night orders.
   * **Bengaluru:** **-₹1.77/order** across 10,070 night orders—high order density brings Bengaluru within ₹2 of break-even.

3. **Free Delivery Lifts Volume (+14.85%) via Subsidy Drag**
   * The `free_delivery` cohort placed **0.7467** night orders/user vs. **0.6501** in `control` (**+14.85% lift**).
   * Waiving delivery fees on ₹475 average baskets directly erodes net revenue per order, while night orders exhibit more than double the refund rate of day orders (**3.71%** vs. **1.66%**).

---

## Key Risks & Data Caveats
* **Unallocated Idle Store-Nights:** 16 store-nights recorded zero orders, leaving **₹36,800** in fixed store overhead outside per-order averages.
* **Cancelled Order GMV Anomaly:** 8,661 `CANCELLED` rows carried **₹4.84M** in positive raw GMV and were strictly excluded from revenue and refund denominators; upstream OMS billing flags require engineering audit.
* **Novelty Decay:** Promotional lift from free delivery must be tracked beyond week 4 to verify whether repeat ordering (85.72% night repeat rate) holds without permanent fee waivers.

---

**Interactive Dashboard:** https://zippto-night-owl-analysis-03.streamlit.app/