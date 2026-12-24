// ESP32 soil moisture sender (Phase 5).
// Sends the RAW ADC value only. Percent is calculated by the dashboard.
// No relay / pump is controlled by this code.
#include <WiFi.h>
#include <HTTPClient.h>

// ---- CHANGE THESE ----
const char* WIFI_SSID     = "YOUR_WIFI_NAME";      // must be a 2.4 GHz network
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char* SERVER_URL    = "http://192.168.1.50:8000/api/readings";  // laptop IP
const char* API_KEY       = "change-this-key-123"; // same as api/sensor_api.py
const char* SENSOR_ID     = "SOIL-1";
// ----------------------

const int SENSOR_PIN = 34;                 // ADC1 pin (ADC2 does not work with WiFi)
const unsigned long SEND_INTERVAL_MS = 60000;  // use 10000 while calibrating
const int SAMPLES = 10;

int readRawAverage() {
  long sum = 0;
  for (int i = 0; i < SAMPLES; i++) {
    sum += analogRead(SENSOR_PIN);
    delay(20);
  }
  return (int)(sum / SAMPLES);
}

void connectWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.print("Connecting to WiFi");
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  int tries = 0;
  while (WiFi.status() != WL_CONNECTED && tries < 40) {
    delay(500);
    Serial.print(".");
    tries++;
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("\nConnected. ESP32 IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("\nWiFi connection failed. Will retry.");
  }
}

bool sendReading(int raw) {
  HTTPClient http;
  http.begin(SERVER_URL);
  http.setTimeout(8000);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-API-Key", API_KEY);
  String body = String("{\"sensor_id\":\"") + SENSOR_ID + "\",\"raw_value\":" + raw + "}";
  int code = http.POST(body);
  Serial.printf("HTTP status: %d\n", code);
  http.end();
  return code == 200;
}

void setup() {
  Serial.begin(115200);
  analogReadResolution(12);
  analogSetPinAttenuation(SENSOR_PIN, ADC_11db);
  connectWifi();
}

void loop() {
  int raw = readRawAverage();
  Serial.printf("RAW ADC: %d\n", raw);
  connectWifi();
  if (WiFi.status() == WL_CONNECTED) {
    sendReading(raw);
  }
  delay(SEND_INTERVAL_MS);
}