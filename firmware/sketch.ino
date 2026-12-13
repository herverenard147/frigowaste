// FrigoWaste sensor for Wokwi (ESP32). NOT COMPILED NOR RUN: written without access to the Wokwi simulator.
// The logic that matters (debounce, event queue) is in mains_logic.h and is tested on a PC.
// GPIO4: mains sense (slide switch in the simulation; on real hardware an optocoupler or a 5 V adapter through a divider).
// GPIO34: NTC thermistor (analog). Serial 115200: lines "EV,<uptime_ms>,<0|1>" and "T,<uptime_ms>,<celsius>".
#include "mains_logic.h"

static const int MAINS_PIN = 4;
static const int NTC_PIN = 34;
static const float BETA = 3950.0;
static const uint32_t SAMPLE_MS = 5000;      // 60000 on a real device

static fw::MainsMonitor monitor(3000);
static uint32_t lastSample = 0;

void setup() {
  Serial.begin(115200);
  pinMode(MAINS_PIN, INPUT_PULLDOWN);
}

void loop() {
  uint32_t now = millis();
  fw::Event e;
  if (monitor.update(now, digitalRead(MAINS_PIN) == HIGH, e)) {
    Serial.printf("EV,%lu,%d\n", (unsigned long)e.ms, e.ok ? 1 : 0);
  }
  if ((uint32_t)(now - lastSample) >= SAMPLE_MS) {
    lastSample = now;
    int a = analogRead(NTC_PIN);
    if (a > 0 && a < 4095) {
      float c = 1.0 / (log(1.0 / (4095.0 / a - 1.0)) / BETA + 1.0 / 298.15) - 273.15;
      Serial.printf("T,%lu,%.1f\n", (unsigned long)now, c);
    }
  }
  delay(50);
}
