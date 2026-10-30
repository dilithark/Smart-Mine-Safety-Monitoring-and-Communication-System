#include <OneWire.h>
#include <DallasTemperature.h>

#define ONE_WIRE_BUS PA0

OneWire oneWire(ONE_WIRE_BUS);
DallasTemperature sensors(&oneWire);

DeviceAddress tempDeviceAddress;

void setup() {
  Serial.begin(115200);
  delay(1000);

  Serial.println();
  Serial.println("======================================");
  Serial.println("STM32F407 DS18B20 Test");
  Serial.println("======================================");

  sensors.begin();

  int deviceCount = sensors.getDeviceCount();

  Serial.print("Number of sensors found: ");
  Serial.println(deviceCount);

  if (deviceCount == 0) {
    Serial.println("ERROR: No DS18B20 detected!");
    while (1);
  }

  if (sensors.getAddress(tempDeviceAddress, 0)) {
    Serial.print("Sensor Address: ");

    for (uint8_t i = 0; i < 8; i++) {
      if (tempDeviceAddress[i] < 16)
        Serial.print("0");
      Serial.print(tempDeviceAddress[i], HEX);
      Serial.print(" ");
    }

    Serial.println();
  } else {
    Serial.println("Could not read sensor address.");
  }

  sensors.setResolution(tempDeviceAddress, 12);

  Serial.println("Initialization Complete!");
}

void loop() {

  sensors.requestTemperatures();

  float temperature = sensors.getTempCByIndex(0);

  if (temperature == DEVICE_DISCONNECTED_C) {
    Serial.println("Sensor disconnected!");
  } else {
    Serial.print("Temperature: ");
    Serial.print(temperature, 2);
    Serial.println(" °C");
  }

  delay(1000);
}
