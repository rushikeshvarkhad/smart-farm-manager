"""Streamlit screens for Phase 7: weather forecast and rain notice."""
import pandas as pd
import streamlit as st

from modules import weather


@st.cache_data(ttl=1800, show_spinner=False)
def _cached_forecast(lat, lon):
    """Cached for 30 minutes so we do not call the service on every click."""
    return weather.fetch_forecast(lat, lon)


def render_rain_notice():
    """Small notice used on the Reminders tab. Stays silent if weather is unavailable."""
    loc = weather.get_location()
    try:
        data = _cached_forecast(loc["latitude"], loc["longitude"])
    except weather.WeatherError:
        st.caption("Weather forecast unavailable (no internet?). Rain notice not shown.")
        return
    advice = weather.rain_advice(data["daily"])
    if advice["level"] == "rain_expected":
        st.warning(f"🌧️ {loc['place']}: {advice['message']}")
    elif advice["level"] == "no_rain_expected":
        st.caption(f"🌤️ {loc['place']}: {advice['message']}")


def render_weather():
    loc = weather.get_location()
    st.subheader(f"Weather forecast: {loc['place']}")
    st.caption("Source: Open-Meteo (real forecast data, needs internet). It is a FORECAST for "
               "the selected coordinates, not a measurement from your field.")

    # ---------- change place ----------
    with st.expander("📍 Change place"):
        q = st.text_input("Search village / town", key="wx_query")
        if st.button("Search"):
            try:
                st.session_state["wx_results"] = weather.search_places(q)
                if not st.session_state["wx_results"]:
                    st.info("No place found. Try another spelling.")
            except (ValueError, weather.WeatherError) as e:
                st.error(str(e))

        results = st.session_state.get("wx_results") or []
        if results:
            pick = st.selectbox(
                "Results", range(len(results)),
                format_func=lambda i: f'{results[i]["name"]}, {results[i]["admin1"]}, '
                                      f'{results[i]["country"]} '
                                      f'({results[i]["latitude"]:.3f}, '
                                      f'{results[i]["longitude"]:.3f})')
            if st.button("Use this place"):
                r = results[pick]
                weather.save_location(r["name"], r["latitude"], r["longitude"])
                st.session_state.pop("wx_results", None)
                st.rerun()

        st.markdown("**Or enter coordinates yourself** (for example from Google Maps)")
        c1, c2, c3 = st.columns(3)
        m_name = c1.text_input("Name", value=loc["place"], key="wx_name")
        m_lat = c2.number_input("Latitude", value=float(loc["latitude"]),
                                format="%.4f", key="wx_lat")
        m_lon = c3.number_input("Longitude", value=float(loc["longitude"]),
                                format="%.4f", key="wx_lon")
        if st.button("Save coordinates"):
            try:
                weather.save_location(m_name, m_lat, m_lon)
                st.rerun()
            except ValueError as e:
                st.error(str(e))

    # ---------- forecast ----------
    if st.button("🔄 Refresh now"):
        _cached_forecast.clear()

    try:
        data = _cached_forecast(loc["latitude"], loc["longitude"])
    except weather.WeatherError as e:
        st.error(f"Weather could not be loaded. Check your internet connection. ({e})")
        return

    advice = weather.rain_advice(data["daily"])
    if advice["level"] == "rain_expected":
        st.warning(f"🌧️ {advice['message']}")
    elif advice["level"] == "no_rain_expected":
        st.success(f"🌤️ {advice['message']}")
    else:
        st.info(advice["message"])
    st.caption(f"Placeholder rule: rain chance ≥ {weather.RAIN_PROB_LIMIT}% or ≥ "
               f"{weather.RAIN_MM_LIMIT:.0f} mm in the next {weather.LOOKAHEAD_DAYS} day(s). "
               "Edit these numbers in modules/weather.py.")

    cur = data["current"]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Temperature now", "-" if cur["temperature"] is None
              else f'{cur["temperature"]:.1f} °C')
    m2.metric("Humidity", "-" if cur["humidity"] is None else f'{cur["humidity"]:.0f} %')
    m3.metric("Rain now", "-" if cur["rain_mm"] is None else f'{cur["rain_mm"]:.1f} mm')
    m4.metric("Wind", "-" if cur["wind_kmh"] is None else f'{cur["wind_kmh"]:.0f} km/h')
    st.caption(f"Fetched at {data['fetched_at']}")

    df = pd.DataFrame(data["daily"])
    st.subheader("7-day forecast")
    show = df.copy()
    show.columns = ["Date", "Max °C", "Min °C", "Rain (mm)", "Rain chance (%)"]
    st.dataframe(show, hide_index=True)

    left, right = st.columns(2)
    with left:
        st.caption("Temperature (°C)")
        st.line_chart(df.set_index("date")[["temp_max", "temp_min"]])
    with right:
        st.caption("Expected rain (mm)")
        st.bar_chart(df.set_index("date")[["rain_mm"]])