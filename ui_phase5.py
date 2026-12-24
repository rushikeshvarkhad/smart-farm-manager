"""Streamlit screen for Phase 5: REAL soil sensor readings from the ESP32."""
import pandas as pd
import streamlit as st

from modules import sensors

STALE_AFTER_MIN = 15  # warn if the newest reading is older than this


def _use_latest(key, value):
    st.session_state[key] = value


def render_real_sensor():
    st.info("🟢 REAL DATA page: rows here were sent by your ESP32. "
            "RAW is the number read from the sensor. Percent is RELATIVE, based on your own "
            "calibration. It is not a laboratory measurement.")

    ids = sensors.real_sensor_ids()
    if not ids:
        st.warning("No real readings received yet. Steps: 1) start the sensor API, "
                   "2) upload the ESP32 code, 3) power the ESP32 on the same WiFi. "
                   "Nothing is shown here until a real device sends data.")
        return

    sid = st.selectbox("Sensor", ids, key="real_sensor_id")
    rows = sensors.list_real_readings(limit=200, sensor_id=sid)
    latest = rows[0]
    cal = sensors.get_calibration(sid)

    age = sensors.minutes_since(latest["recorded_at"])
    if age > STALE_AFTER_MIN:
        st.warning(f"⚠️ Last reading is {age:.0f} minutes old. The ESP32 may be offline, "
                   "so the numbers below are OLD. Do not rely on them.")
    else:
        st.caption(f"Last reading {age:.0f} minute(s) ago (time stored in UTC).")

    m1, m2, m3 = st.columns(3)
    m1.metric("Latest RAW value", latest["raw_value"])
    if latest["moisture_percent"] is None:
        m2.metric("Relative moisture", "Not calibrated")
        m3.metric("Status", "-")
    else:
        m2.metric("Relative moisture", f'{latest["moisture_percent"]:.1f} %')
        m3.metric("Status (placeholder limits)", sensors.classify(latest["moisture_percent"]))
        st.caption(f"Placeholder limits: Dry below {sensors.DRY_BELOW:.0f}%, Wet above "
                   f"{sensors.WET_ABOVE:.0f}%. Decide your own limits from field experience.")

    # ---------- Calibration ----------
    with st.expander("🔧 Calibration", expanded=cal is None):
        st.write("Measure two points with YOUR sensor: **DRY** (sensor in air, or in fully "
                 "dry soil) and **WET** (sensor in water up to the marked line, or in fully "
                 "soaked soil). Wait until the RAW value is steady, then use the buttons.")
        dry_key, wet_key = f"cal_dry_{sid}", f"cal_wet_{sid}"
        if dry_key not in st.session_state:
            st.session_state[dry_key] = cal["dry_raw"] if cal else 0
        if wet_key not in st.session_state:
            st.session_state[wet_key] = cal["wet_raw"] if cal else 0

        b1, b2 = st.columns(2)
        b1.button("Use latest RAW as DRY", on_click=_use_latest,
                  args=(dry_key, latest["raw_value"]))
        b2.button("Use latest RAW as WET", on_click=_use_latest,
                  args=(wet_key, latest["raw_value"]))

        c1, c2 = st.columns(2)
        dry = c1.number_input("DRY raw value (higher number)", min_value=0,
                              max_value=sensors.ADC_MAX, step=1, key=dry_key)
        wet = c2.number_input("WET raw value (lower number)", min_value=0,
                              max_value=sensors.ADC_MAX, step=1, key=wet_key)
        if st.button("Save calibration"):
            try:
                sensors.set_calibration(sid, dry, wet)
                st.success("Calibration saved ✅")
                st.rerun()
            except ValueError as e:
                st.error(str(e))
        if cal:
            st.caption(f'Saved: DRY = {cal["dry_raw"]}, WET = {cal["wet_raw"]}')

    # ---------- Chart and table ----------
    df = pd.DataFrame(rows).sort_values("id").set_index("id")
    if cal:
        chart = df[["moisture_percent"]].copy()
        chart.columns = ["Relative moisture % (REAL)"]
    else:
        chart = df[["raw_value"]].copy()
        chart.columns = ["RAW value (REAL, not calibrated)"]
    st.line_chart(chart)

    show = pd.DataFrame(rows)[["id", "sensor_id", "raw_value", "moisture_percent",
                               "source", "recorded_at"]]
    show.columns = ["ID", "Sensor", "RAW", "Relative moisture %", "Source",
                    "Recorded at (UTC)"]
    st.dataframe(show, hide_index=True)

    with st.expander("⚠️ Delete all readings of this sensor"):
        if st.checkbox("I am sure", key="confirm_del_real") and st.button("Delete readings"):
            n = sensors.delete_real_readings(sid)
            st.success(f"Deleted {n} readings.")
            st.rerun()