"""Streamlit screens for Phase 4: reminders, work log, simulated sensor."""
import datetime as dt

import pandas as pd
import streamlit as st

from modules import activities, farm, planner, sensors
import ui_weather

def _crop_label(crops, crop_id):
    c = next(c for c in crops if c["id"] == crop_id)
    return f'{c["crop_name"]} ({c["farm_name"]}) #{c["id"]}'


# ---------------- Reminders ----------------
def render_reminders():
    st.subheader("Irrigation reminders")
    ui_weather.render_rain_notice()
    st.subheader("Irrigation reminders")
    st.caption("Rule-based: last irrigation date (from the Work Log, or the sowing date if "
               "none) + interval from data/irrigation_intervals.csv. It does NOT use "
               "sensors, rainfall or weather. Intervals are SAMPLE values; edit the CSV.")

    rows = planner.irrigation_reminders()
    if not rows:
        st.info("No active crops. Add a crop in the 'Crops' tab.")
    else:
        overdue = [r for r in rows if r["status"] in ("Overdue", "Due today")]
        if overdue:
            names = ", ".join(f'{r["crop_name"]} #{r["crop_id"]}' for r in overdue)
            st.warning(f"Irrigation due or overdue: {names}")
        df = pd.DataFrame(rows)[["crop_id", "crop_name", "farm_name", "last_date", "basis",
                                 "interval_days", "next_due", "days_left", "status"]]
        df.columns = ["ID", "Crop", "Farm", "Last irrigation", "Based on",
                      "Interval (days)", "Next due", "Days left", "Status"]
        st.dataframe(df, hide_index=True)
        if any(r["status"] == "No plan data" for r in rows):
            st.info("Some crops have no row in data/irrigation_intervals.csv. "
                    "Add a row with the same crop name.")
        st.caption("After irrigating, add an 'Irrigation' entry in the Work Log tab.")

    st.divider()
    st.subheader("Fertilizer schedule")
    st.warning("This is only a timing schedule. Fertilizer quantities are NOT calculated here. "
               "Use your Soil Health Card and advice from your local KVK / agriculture officer.")
    st.caption("Each 'Fertilizer' entry in the Work Log marks the next stage as Done.")

    sched = planner.fertilizer_schedule()
    if not sched:
        st.info("No schedule available. Check that your crop names exist in "
                "data/fertilizer_plan.csv.")
    else:
        df = pd.DataFrame(sched)[["crop_id", "crop_name", "farm_name", "stage", "due_date",
                                  "days_left", "status", "guidance"]]
        df.columns = ["ID", "Crop", "Farm", "Stage", "Due date", "Days left",
                      "Status", "Guidance"]
        st.dataframe(df, hide_index=True)


# ---------------- Work log ----------------
def render_worklog():
    crops = farm.list_crops()
    if not crops:
        st.warning("Please add a crop in the 'Crops' tab first.")
        return

    st.subheader("Add a work entry")
    st.caption("Costs go in the Expenses tab. This log records WHAT was done and WHEN.")
    with st.form("activity_form", clear_on_submit=True):
        c1, c2 = st.columns(2)
        a_crop = c1.selectbox("Crop *", [c["id"] for c in crops],
                              format_func=lambda i: _crop_label(crops, i))
        a_type = c2.selectbox("Work type *", activities.ACTIVITY_TYPES)
        a_date = c1.date_input("Date *", value=dt.date.today())
        a_notes = c2.text_input("Notes (e.g. drip 2 hours, Urea given)")
        if st.form_submit_button("Save entry"):
            try:
                activities.add_activity(a_crop, a_type, a_date, a_notes)
                st.success("Entry saved ✅")
            except ValueError as e:
                st.error(str(e))

    st.subheader("Work log")
    flt = st.selectbox("Show entries for", [None] + [c["id"] for c in crops],
                       format_func=lambda i: "All crops" if i is None
                       else _crop_label(crops, i), key="log_filter")
    rows = activities.list_activities(crop_id=flt)
    if rows:
        df = pd.DataFrame(rows)[["id", "crop_name", "farm_name", "activity_type",
                                 "activity_date", "notes"]]
        df.columns = ["ID", "Crop", "Farm", "Work", "Date", "Notes"]
        st.dataframe(df, hide_index=True)

        with st.expander("⚠️ Delete an entry"):
            del_id = st.selectbox(
                "Entry to delete", [r["id"] for r in rows],
                format_func=lambda i: next(
                    f'#{r["id"]} {r["activity_type"]} {r["crop_name"]} ({r["activity_date"]})'
                    for r in rows if r["id"] == i))
            if st.button("Delete entry"):
                activities.delete_activity(del_id)
                st.rerun()
    else:
        st.info("No entries yet.")


# ---------------- Simulated sensor ----------------
def render_sensors():
    st.error("🔶 SIMULATED DATA: the numbers on this page are random values created by "
             "the program. They are NOT from a real soil sensor. Do not use them to "
             "decide on irrigation. Real sensor data comes in Phase 5.")

    if st.button("Generate one simulated reading"):
        sensors.generate_simulated_reading("SIM-1")
        st.rerun()

    readings = sensors.list_readings(limit=100)
    if not readings:
        st.info("No readings yet. Click the button above.")
        return

    latest = readings[0]
    st.metric(f'Latest (SIMULATED, {latest["sensor_id"]})',
              f'{latest["moisture_percent"]:.1f} %',
              delta=sensors.classify(latest["moisture_percent"]) + " (simulated)",
              delta_color="off")
    st.caption(f"Placeholder thresholds: Dry below {sensors.DRY_BELOW:.0f}%, "
               f"Wet above {sensors.WET_ABOVE:.0f}%. Real thresholds need calibration "
               "of your own sensor in your own soil.")

    df = pd.DataFrame(readings)
    chart = df.sort_values("id").set_index("id")[["moisture_percent"]]
    chart.columns = ["Moisture % (SIMULATED)"]
    st.line_chart(chart)

    show = df[["id", "sensor_id", "moisture_percent", "source", "recorded_at"]]
    show.columns = ["ID", "Sensor", "Moisture %", "Source", "Recorded at (UTC)"]
    st.dataframe(show, hide_index=True)

    with st.expander("⚠️ Delete all simulated readings"):
        if st.checkbox("I am sure", key="confirm_del_sim") and st.button("Delete simulated"):
            sensors.delete_simulated_readings()
            st.rerun()