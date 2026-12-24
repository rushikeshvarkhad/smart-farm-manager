"""Small web API that receives raw readings from the ESP32.

Run from the project folder:
    uvicorn api.sensor_api:app --host 0.0.0.0 --port 8000

Use it only on your home/farm WiFi network. Do NOT expose it to the internet.
"""
import hmac
import os

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from modules import sensors

# CHANGE THIS to your own secret, and use the same text in the ESP32 code.
API_KEY = os.environ.get("SENSOR_API_KEY", "change-this-key-123")

app = FastAPI(title="Smart Farm Sensor API")


class ReadingIn(BaseModel):
    sensor_id: str = Field(min_length=1, max_length=32)
    raw_value: int = Field(ge=0, le=4095)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/readings")
def post_reading(reading: ReadingIn, x_api_key: str = Header(default="")):
    if not hmac.compare_digest(x_api_key.encode(), API_KEY.encode()):
        raise HTTPException(status_code=401, detail="Invalid API key")
    try:
        new_id = sensors.save_real_reading(reading.sensor_id, reading.raw_value)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"status": "saved", "id": new_id}