import pandas as pd
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl Dashboard", layout="wide")
cube = pd.read_csv("data/dashboard_cube.csv")
repeat = pd.read_csv("data/repeat_rates.csv")
city_summary = pd.read_csv("data/city_night_summary.csv")
exp_weekly = pd.read_csv("data/experiment_weekly.csv")
exp_summary = pd.read_csv("data/experiment_summary.csv")
answers = pd.read_csv("data/answer_table.csv")
dq = pd.read_csv("data/data_quality.csv")

st.title("Zippto Night Owl Dashboard")
st.caption("Since launch 28 Sep–22 Nov 2026 (56 nights) · Night = 00:00–04:00 IST · Cleaned delivered orders")
st.info("Verdict: Night margin −₹21.52/order vs Day +₹97.17/order. Keep Bengaluru + Mumbai at night with ₹25 fee. "
        "Consolidate Gurugram + Hyderabad night stores. Do not roll out free delivery — lift faded from +36.6% (week 1) to ~0% (week 8).")

st.sidebar.header("Filters")
city = st.sidebar.selectbox("City", ["All", "Bengaluru", "Mumbai", "Gurugram", "Hyderabad"])
band = st.sidebar.selectbox("Hour band", ["All", "00-04", "Day", "06-12", "12-18", "18-22", "22-24"])
week = st.sidebar.selectbox("Week since launch", ["All"] + [str(i) for i in range(1, 9)])
group = st.sidebar.selectbox("Experiment group", ["All", "free_delivery", "control"])

def slice_cube(city, band, week, group):
    df = cube.copy()
    if city != "All": df = df[df.city == city]
    if band == "Day": df = df[df.hour_band != "00-04"]
    elif band != "All": df = df[df.hour_band == band]
    if week != "All": df = df[df.week_since_launch == int(week)]
    if group != "All": df = df[df.experiment_group == group]
    return df

def metrics(city, band, week, group):
    df = slice_cube(city, band, week, group)
    orders = df.orders.sum(); gmv = df.gmv.sum(); net_gmv = df.net_gmv.sum()
    margin_pre = df.margin_pre.sum(); ontime = df.ontime.sum(); night = df.night_orders.sum()
    store_cost = 0
    if band in ("All", "00-04"):
        stores = 16 if city == "All" else 4
        nights = 56 if week == "All" else 7
        store_cost = 2300 * stores * nights
        if group != "All":
            all_night = slice_cube(city, band, week, "All").night_orders.sum()
            store_cost = store_cost * night / all_night if all_night else 0
    rep = repeat[(repeat.city == city) & (repeat.hour_band == band) &
                 (repeat.week.astype(str) == str(week)) & (repeat.experiment_group == group)]
    customers = int(rep.customers.iloc[0]) if len(rep) else 0
    repeat_customers = int(rep.repeat_customers.iloc[0]) if len(rep) else 0
    return {
        "orders": orders, "gmv": gmv, "net_gmv": net_gmv,
        "aov": gmv / orders if orders else 0,
        "margin_per_order": (margin_pre - store_cost) / orders if orders else 0,
        "margin_total": margin_pre - store_cost,
        "ontime_pct": 100 * ontime / orders if orders else 0,
        "repeat_pct": 100 * repeat_customers / customers if customers else 0,
        "customers": customers,
    }

m = metrics(city, band, week, group)
cols = st.columns(4)
cols[0].metric("Orders", f"{m['orders']:,.0f}")
cols[1].metric("GMV", f"₹{m['gmv']:,.0f}")
cols[2].metric("Net GMV", f"₹{m['net_gmv']:,.0f}")
cols[3].metric("AOV", f"₹{m['aov']:,.2f}")
cols = st.columns(4)
cols[0].metric("Margin / order", f"₹{m['margin_per_order']:,.2f}")
cols[1].metric("Margin total", f"₹{m['margin_total']:,.0f}")
cols[2].metric("On-time %", f"{m['ontime_pct']:.1f}%")
cols[3].metric("Repeat rate %", f"{m['repeat_pct']:.1f}%")

tab1, tab2, tab3, tab4 = st.tabs(["Overview", "Unit Economics", "Experiment", "Data Quality + 12 Answers"])

with tab1:
    st.subheader("Drill-down: city × hour band")
    rows = []
    for c in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        for b in ["00-04", "06-12", "12-18", "18-22", "22-24"]:
            mm = metrics(c, b, week, group)
            rows.append({"city": c, "hour_band": b, "orders": mm["orders"], "aov": round(mm["aov"], 2),
                         "margin_per_order": round(mm["margin_per_order"], 2),
                         "on_time_pct": round(mm["ontime_pct"], 1), "repeat_pct": round(mm["repeat_pct"], 1)})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    st.subheader("Orders by week")
    weekly = [metrics(city, band, str(w), group)["orders"] for w in range(1, 9)]
    st.bar_chart(pd.DataFrame({"week": range(1, 9), "orders": weekly}).set_index("week"))

with tab2:
    st.subheader("Night margin by city")
    st.bar_chart(city_summary.set_index("city")["margin_per_night_order"])
    st.dataframe(city_summary, use_container_width=True, hide_index=True)
    st.write("Break-even density: 47.2 orders/store-night at current fee mix; 37.1 if everyone pays ₹25. "
             "Bengaluru (45.0) and Mumbai (40.1) clear the second bar; Gurugram (23.4) and Hyderabad (22.6) clear neither.")

with tab3:
    st.subheader("Free delivery vs control")
    st.dataframe(exp_summary, use_container_width=True, hide_index=True)
    st.subheader("Weekly lift % — novelty effect")
    st.line_chart(exp_weekly.set_index("week")["lift_pct"])
    st.write("Night orders/user: free 0.7467 vs control 0.6501 (+14.85%). Conversion flat, AOV unchanged, margin/user down.")

with tab4:
    st.subheader("Data quality")
    st.dataframe(dq, use_container_width=True, hide_index=True)
    st.subheader("12 answers")
    st.dataframe(answers, use_container_width=True, hide_index=True)

st.caption("Margin = 0.22×(GMV−discount)+delivery fee − rider by IST hour − ₹7 packaging − night store cost "
           "(₹2,300 × night stores × nights; pro-rata by night-order share when an experiment group is selected). "
           "Repeat rate = customers with 2+ orders in the selected slice / customers with 1+ in the slice.")
