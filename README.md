# Smart Farm Manager

Farm management web app: farms, crops, expenses, income, profit/loss,
work log, irrigation reminders, weather, and multi-user login with invite codes.
Built with Python, Streamlit, SQLite and FastAPI. MCA mini project.

## What is real and what is not
- Real: records, calculations, dashboard, login, weather forecast (Open-Meteo).
- Rule-based: irrigation reminders and fertilizer schedule use SAMPLE values in `data/*.csv`.
  Always confirm with your Soil Health Card / local KVK.
- Simulated: the "Sensor (Simulated)" tab shows random numbers.
- The ESP32 code and sensor API are included and tested in software only (no hardware used).
- Not built: pump control, crop disease detection.

## Run
    python -m venv venv
    venv\Scripts\activate
    pip install -r requirements.txt
    streamlit run app.py

The first account created becomes the owner. Other users join with an invite code.

## Test
    python -m pytest -v

## Author
Rushikesh Varkhad, MCA first year , College = IMRD,SIRPUR