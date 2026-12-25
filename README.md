# Zippto Night Owl — Does midnight-to-4 AM delivery burn cash, or build a habit?

Data analysis for Zippto's night delivery launch (28 Sep 2026) across Bengaluru, Mumbai, Gurugram and Hyderabad.
16 weeks, ~340k raw order rows, cleaned to 316,981 delivered orders.

## Headline findings
- Night margin **−₹21.52/order** vs day **+₹97.17/order**. Each night order earns +₹48.71 before night store cost;
  keeping 16 stores open costs ₹70.23/night order. It is a density problem, not a per-order problem.
- By city (night): Bengaluru −₹1.77, Mumbai −₹9.41, Gurugram −₹50.65, Hyderabad −₹52.14 per order.
- Free-delivery experiment: **+14.85%** night orders/user (0.7467 vs 0.6501), but conversion flat, AOV unchanged,
  margin per assigned user down, and weekly lift decayed **+36.6% (week 1) → ~0% (week 8)** — novelty, not habit.
- Night repeat rate 85.72%, on-time 80.31%. Night users show no day-order halo and no cannibalisation.
- **Recommendation:** keep Bengaluru + Mumbai at night with a ₹25 fee; consolidate Gurugram + Hyderabad from
  4 night stores each to 2 (or pause); do not roll out free delivery.

## What's in this repo
- `queries.sql` — cleaning views + SQL for all 12 business questions (SQLite dialect)
- `notebook.ipynb` — analysis notebook (cleaning, margin, experiment)
- `analysis.py`, `clean.py`, `run_sql.py` — reproducible Python pipelines (SQL and Python cross-checked)
- `streamlit_app.py` + `data/` — live dashboard (filters: city, hour band, week, experiment group;
  KPIs: orders, GMV, net GMV, AOV, margin/order, repeat rate, on-time %; drill-down city × hour band)
- `powerbi/` — Power BI DAX measures, Power Query cleaning code, theme and build guide

## Run the dashboard locally
```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Data quality (key decisions)
- Duplicates: **3,702** by `order_id` (only 1,133 exact duplicates; the rest are app-IST + legacy-UTC copies
  of the same order, sometimes with a different city spelling).
- UTC/IST: **102,224** legacy_pos rows are UTC (`Z` suffix) — converted +5h30m to IST before night classification.
- City spellings: 13 raw values mapped to 4 canonical cities. Test orders (900 unique, GMV ₹1) excluded.
- Refunds are negative rows (`order_id` + `-R`, timestamp +6h) linked back to the original order.

## Margin formula
Net revenue = 22% × (GMV − discount) + delivery fee.
Margin = net revenue − rider cost by IST hour − ₹7 packaging − night store cost
(₹2,300 × 16 night stores × 56 nights = ₹20,60,800, including zero-order store-nights; there were none).
