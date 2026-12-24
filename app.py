"""Smart Farm Manager - Phase 3: Home dashboard + farms, crops, expenses, income, profit/loss."""
import datetime as dt

import pandas as pd
import plotly.express as px
import streamlit as st

from database.db import init_db
from modules import dashboard, expenses, farm, income, summary
from modules import dashboard, expenses, farm, income, summary
import ui_phase4
import ui_phase5
import ui_auth
import ui_weather

st.set_page_config(page_title="Smart Farm Manager", page_icon="🌾", layout="wide")

current_user = ui_auth.require_login()


st.title("🌾 Smart Farm Manager")
st.caption("Phase 3: Dashboard and records from data you enter yourself "
           "(no sensor data)")

tab_home, tab_farm, tab_crop, tab_exp, tab_inc, tab_pl, tab_rem, tab_log, tab_sensor, tab_real, tab_weather = st.tabs(
    ["🏠 Home", "🏡 Farms", "🌱 Crops", "💸 Expenses", "💰 Income", "📊 Profit / Loss",
     "⏰ Reminders", "📝 Work Log", "📡 Sensor (Simulated)", "🟢 Real Sensor",
     "🌦️ Weather"]
)

def money(value):
    return f"₹{value:,.2f}"


def farm_label(farms, farm_id):
    return next(f["name"] for f in farms if f["id"] == farm_id)


def crop_label(crops, crop_id):
    c = next(c for c in crops if c["id"] == crop_id)
    return f'{c["crop_name"]} ({c["farm_name"]}) #{c["id"]}'


def sowing_text(days):
    if days < 0:
        return f"Sowing in {abs(days)} days"
    if days == 0:
        return "Sown today"
    return f"Sown {days} days ago"


def harvest_text(days):
    if days is None:
        return "No harvest date entered"
    if days < 0:
        return f"Expected harvest date passed {abs(days)} days ago"
    if days == 0:
        return "Expected harvest: today"
    return f"{days} days to expected harvest"


# ---------------- Home tab ----------------
with tab_home:
    ov = dashboard.overview()
    if ov["farm_count"] == 0:
        st.info("Welcome! Start by adding a farm in the 'Farms' tab.")
    else:
        a1, a2, a3 = st.columns(3)
        a1.metric("Farms", ov["farm_count"])
        a2.metric("Active crops", ov["active_crops"])
        a3.metric("Total farm area (acres)", f'{ov["total_acres"]:.2f}')

        b1, b2, b3 = st.columns(3)
        b1.metric("Total expense", money(ov["total_expense"]))
        b2.metric("Total income", money(ov["total_income"]))
        b3.metric("Profit / Loss", money(ov["profit"]),
                  delta="Profit" if ov["profit"] >= 0 else "Loss",
                  delta_color="normal" if ov["profit"] >= 0 else "inverse")

        st.subheader("Active crops")
        cards = dashboard.active_crop_cards()
        if cards:
            for start in range(0, len(cards), 3):
                cols = st.columns(3)
                for col, c in zip(cols, cards[start:start + 3]):
                    with col:
                        with st.container(border=True):
                            st.markdown(f"**{c['crop_name']}**")
                            st.caption(f"{c['farm_name']} · {c['area_acres']} acres")
                            st.write(sowing_text(c["days_since_sowing"]))
                            st.write(harvest_text(c["days_to_harvest"]))
        else:
            st.info("No active crops. Add one in the 'Crops' tab.")

        left, right = st.columns(2)

        with left:
            st.subheader("Monthly expenses")
            monthly = dashboard.monthly_expenses()
            if monthly:
                mdf = pd.DataFrame(monthly)
                fig = px.bar(mdf, x="month", y="amount",
                             labels={"month": "Month", "amount": "Expense (₹)"})
                st.plotly_chart(fig)
            else:
                st.info("No expenses recorded yet.")

        with right:
            st.subheader("Profit / Loss by crop")
            sums = summary.all_crop_summaries()
            if sums:
                pdf = pd.DataFrame(sums)
                pdf["Crop"] = pdf["crop_name"] + " #" + pdf["crop_id"].astype(str)
                pdf["Result"] = pdf["profit"].apply(lambda v: "Profit" if v >= 0 else "Loss")
                fig2 = px.bar(pdf, x="Crop", y="profit", color="Result",
                              color_discrete_map={"Profit": "green", "Loss": "red"},
                              labels={"profit": "Profit / Loss (₹)"})
                st.plotly_chart(fig2)
                st.caption("A crop not yet sold shows a loss until you add its income.")
            else:
                st.info("No crops yet.")

# ---------------- Farms tab ----------------
with tab_farm:
    st.subheader("Add a new farm")
    with st.form("farm_form", clear_on_submit=True):
        c1, c2 = st.columns(2)
        name = c1.text_input("Farm name *")
        location = c2.text_input("Village / Gat number")
        area = c1.number_input("Area (acres) *", min_value=0.0, step=0.25, format="%.2f")
        soil = c2.selectbox("Soil type",
                            ["Black (Regur)", "Red", "Medium", "Light / Murum", "Other"])
        water = c1.selectbox("Water source",
                             ["Well", "Borewell", "Canal", "Farm pond", "River", "Other"])
        irrigation = c2.selectbox("Irrigation type", ["Drip", "Sprinkler", "Flood", "Mixed"])
        if st.form_submit_button("Save farm"):
            try:
                farm.add_farm(name, location, area, soil, water, irrigation)
                st.success("Farm saved ✅")
            except ValueError as e:
                st.error(str(e))

    st.subheader("My farms")
    farms = farm.list_farms()
    if farms:
        df = pd.DataFrame(farms).drop(columns=["created_at"])
        df.columns = ["ID", "Name", "Location", "Area (acres)", "Soil",
                      "Water source", "Irrigation"]
        st.dataframe(df, hide_index=True)

        with st.expander("⚠️ Delete a farm (its crops and records will also be deleted)"):
            del_id = st.selectbox("Farm to delete", [f["id"] for f in farms],
                                  format_func=lambda i: farm_label(farms, i))
            confirm = st.checkbox("I am sure", key="confirm_del_farm")
            if st.button("Delete farm") and confirm:
                farm.delete_farm(del_id)
                st.rerun()
    else:
        st.info("No farms added yet.")

# ---------------- Crops tab ----------------
with tab_crop:
    farms = farm.list_farms()
    if not farms:
        st.warning("Please add a farm in the 'Farms' tab first.")
    else:
        st.subheader("Add a new crop")
        with st.form("crop_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            farm_id = c1.selectbox("Farm *", [f["id"] for f in farms],
                                   format_func=lambda i: farm_label(farms, i))
            crop_name = c2.text_input("Crop name * (e.g. Soybean, Onion, Sugarcane, Tomato)")
            variety = c1.text_input("Variety")
            c_area = c2.number_input("Crop area (acres) *", min_value=0.0,
                                     step=0.25, format="%.2f")
            sowing = c1.date_input("Sowing / planting date *", value=dt.date.today())
            harvest = c2.date_input("Expected harvest date",
                                    value=dt.date.today() + dt.timedelta(days=120))
            notes = st.text_area("Notes")
            if st.form_submit_button("Save crop"):
                try:
                    farm.add_crop(farm_id, crop_name, c_area, sowing, harvest, variety, notes)
                    st.success("Crop saved ✅")
                except ValueError as e:
                    st.error(str(e))

        st.subheader("My crops")
        crops = farm.list_crops()
        if crops:
            df = pd.DataFrame(crops)[["id", "farm_name", "crop_name", "variety",
                                      "area_acres", "sowing_date",
                                      "expected_harvest_date", "status"]]
            df.columns = ["ID", "Farm", "Crop", "Variety", "Area (acres)",
                          "Sowing", "Expected harvest", "Status"]
            st.dataframe(df, hide_index=True)

            st.markdown("**Change status**")
            c1, c2, c3 = st.columns([2, 2, 1])
            sel = c1.selectbox("Crop", [c["id"] for c in crops],
                               format_func=lambda i: crop_label(crops, i))
            new_status = c2.selectbox("New status", farm.CROP_STATUSES)
            if c3.button("Update"):
                farm.update_crop_status(sel, new_status)
                st.rerun()
        else:
            st.info("No crops added yet.")

# ---------------- Expenses tab ----------------
with tab_exp:
    crops = farm.list_crops()
    if not crops:
        st.warning("Please add a crop in the 'Crops' tab first.")
    else:
        st.subheader("Add an expense")
        with st.form("expense_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            e_crop = c1.selectbox("Crop *", [c["id"] for c in crops],
                                  format_func=lambda i: crop_label(crops, i))
            e_cat = c2.selectbox("Category *", expenses.EXPENSE_CATEGORIES)
            e_amount = c1.number_input("Amount (₹) *", min_value=0.0, step=100.0,
                                       format="%.2f")
            e_date = c2.date_input("Date *", value=dt.date.today())
            e_desc = st.text_input("Description (e.g. Urea 2 bags, Spraying labour)")
            if st.form_submit_button("Save expense"):
                try:
                    expenses.add_expense(e_crop, e_cat, e_amount, e_date, e_desc)
                    st.success("Expense saved ✅")
                except ValueError as e:
                    st.error(str(e))

        st.subheader("Expense records")
        filter_crop = st.selectbox(
            "Show expenses for", [None] + [c["id"] for c in crops],
            format_func=lambda i: "All crops" if i is None else crop_label(crops, i),
            key="exp_filter")
        exp_rows = expenses.list_expenses(crop_id=filter_crop)
        if exp_rows:
            df = pd.DataFrame(exp_rows)[["id", "crop_name", "farm_name", "category",
                                         "description", "amount", "expense_date"]]
            df.columns = ["ID", "Crop", "Farm", "Category", "Description",
                          "Amount (₹)", "Date"]
            st.dataframe(df, hide_index=True)
            st.markdown(f"**Total shown: {money(sum(r['amount'] for r in exp_rows))}**")

            with st.expander("⚠️ Delete an expense"):
                del_exp = st.selectbox(
                    "Expense to delete", [r["id"] for r in exp_rows],
                    format_func=lambda i: next(
                        f'#{r["id"]} {r["category"]} {money(r["amount"])} ({r["expense_date"]})'
                        for r in exp_rows if r["id"] == i))
                if st.button("Delete expense"):
                    expenses.delete_expense(del_exp)
                    st.rerun()
        else:
            st.info("No expenses recorded yet.")

# ---------------- Income tab ----------------
with tab_inc:
    crops = farm.list_crops()
    if not crops:
        st.warning("Please add a crop in the 'Crops' tab first.")
    else:
        st.subheader("Add income (sale of produce)")
        st.caption("1 quintal = 100 kg. Total = quantity x rate.")
        with st.form("income_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            i_crop = c1.selectbox("Crop *", [c["id"] for c in crops],
                                  format_func=lambda i: crop_label(crops, i))
            i_date = c2.date_input("Sale date *", value=dt.date.today())
            i_qty = c1.number_input("Quantity sold (quintal) *", min_value=0.0,
                                    step=0.5, format="%.2f")
            i_rate = c2.number_input("Rate per quintal (₹) *", min_value=0.0,
                                     step=50.0, format="%.2f")
            i_notes = st.text_input("Notes (e.g. buyer name, market)")
            if st.form_submit_button("Save income"):
                try:
                    income.add_income(i_crop, i_qty, i_rate, i_date, i_notes)
                    st.success(f"Income saved ✅  Total = {money(i_qty * i_rate)}")
                except ValueError as e:
                    st.error(str(e))

        st.subheader("Income records")
        filter_crop_i = st.selectbox(
            "Show income for", [None] + [c["id"] for c in crops],
            format_func=lambda i: "All crops" if i is None else crop_label(crops, i),
            key="inc_filter")
        inc_rows = income.list_income(crop_id=filter_crop_i)
        if inc_rows:
            df = pd.DataFrame(inc_rows)[["id", "crop_name", "farm_name", "quantity_qtl",
                                         "rate_per_qtl", "amount", "income_date", "notes"]]
            df.columns = ["ID", "Crop", "Farm", "Quantity (qtl)", "Rate (₹/qtl)",
                          "Amount (₹)", "Date", "Notes"]
            st.dataframe(df, hide_index=True)
            st.markdown(f"**Total shown: {money(sum(r['amount'] for r in inc_rows))}**")

            with st.expander("⚠️ Delete an income record"):
                del_inc = st.selectbox(
                    "Record to delete", [r["id"] for r in inc_rows],
                    format_func=lambda i: next(
                        f'#{r["id"]} {r["crop_name"]} {money(r["amount"])} ({r["income_date"]})'
                        for r in inc_rows if r["id"] == i))
                if st.button("Delete income record"):
                    income.delete_income(del_inc)
                    st.rerun()
        else:
            st.info("No income recorded yet.")

# ---------------- Profit / Loss tab ----------------
with tab_pl:
    pl_farms = farm.list_farms()
    if not pl_farms:
        st.info("Add a farm, crops, expenses and income to see profit/loss here.")
    else:
        pl_farm_id = st.selectbox(
            "Select farm", [None] + [f["id"] for f in pl_farms],
            format_func=lambda i: "All farms" if i is None else farm_label(pl_farms, i),
            key="pl_farm")

        summaries = summary.all_crop_summaries(farm_id=pl_farm_id)
        if not summaries:
            st.info("No crops found for this selection. Add crops, expenses and income first.")
        else:
            title = ("All farms" if pl_farm_id is None
                     else farm_label(pl_farms, pl_farm_id))
            st.subheader(f"Summary: {title}")

            t = summary.totals(summaries)
            m1, m2, m3 = st.columns(3)
            m1.metric("Total expense", money(t["total_expense"]))
            m2.metric("Total income", money(t["total_income"]))
            m3.metric("Profit / Loss", money(t["profit"]),
                      delta="Profit" if t["profit"] >= 0 else "Loss",
                      delta_color="normal" if t["profit"] >= 0 else "inverse")

            st.caption("Note: these figures use only the records you entered. "
                       "A crop that is not yet sold will show a loss until you add its income.")

            st.subheader("Crop-wise summary")
            df = pd.DataFrame(summaries)[["crop_id", "crop_name", "farm_name", "area_acres",
                                          "status", "total_expense", "total_income",
                                          "profit", "profit_per_acre"]]
            df.columns = ["ID", "Crop", "Farm", "Area (acres)", "Status", "Expense (₹)",
                          "Income (₹)", "Profit/Loss (₹)", "Profit/Loss per acre (₹)"]
            st.dataframe(df, hide_index=True)

            st.subheader("Expense vs income by crop")
            chart_df = pd.DataFrame(summaries)
            chart_df["label"] = chart_df["crop_name"] + " #" + chart_df["crop_id"].astype(str)
            chart_df = chart_df.set_index("label")[["total_expense", "total_income"]]
            chart_df.columns = ["Expense", "Income"]
            st.bar_chart(chart_df)

            st.subheader("Expense breakdown by category")
            pl_crops = farm.list_crops(farm_id=pl_farm_id)
            pick = st.selectbox(
                "Crop", [None] + [c["id"] for c in pl_crops],
                format_func=lambda i: ("All crops in this selection" if i is None
                                       else crop_label(pl_crops, i)),
                key="pl_filter")
            by_cat = summary.expense_by_category(crop_id=pick, farm_id=pl_farm_id)
            if by_cat:
                cat_df = pd.DataFrame({"Category": list(by_cat.keys()),
                                       "Amount": list(by_cat.values())}).set_index("Category")
                st.bar_chart(cat_df)
            else:
                st.info("No expenses recorded for this selection.")

# ---------------- Phase 4 tabs ----------------
with tab_rem:
    ui_phase4.render_reminders()

with tab_log:
    ui_phase4.render_worklog()

with tab_sensor:
    ui_phase4.render_sensors() 
with tab_real:
    ui_phase5.render_real_sensor() 
    with tab_weather:
        ui_weather.render_weather()                  