#include <Arduino.h>
#include "s8_uart.h"

HardwareSerial S8Serial(USART3);

S8_UART *sensor_S8;
S8_sensor sensor;

void setup() {
  // USB Serial Monitor
  Serial.begin(115200);
  while (!Serial);

  Serial.println();
  Serial.println("=================================");
  Serial.println("Senseair S8 CO2 Sensor Test");
  Serial.println("=================================");

  // UART to Senseair S8
  S8Serial.begin(9600);

  sensor_S8 = new S8_UART(S8Serial);

  // Wait for sensor
  Serial.print("Connecting");

  sensor_S8->get_firmware_version(sensor.firm_version);
  int len = strlen(sensor.firm_version);
  int tries = 0;

  while (len == 0 && tries < 40) {
    Serial.print(".");
    delay(250);

    sensor_S8->get_firmware_version(sensor.firm_version);
    len = strlen(sensor.firm_version);
    tries++;
  }

  Serial.println();

  if (len == 0) {
    Serial.println("Failed to detect Senseair S8!");
    while (1);
  }

  Serial.print("Firmware : ");
  Serial.println(sensor.firm_version);

  sensor.sensor_id = sensor_S8->get_sensor_ID();

  Serial.print("Sensor ID: ");
  Serial.println(sensor.sensor_id);

  Serial.println();
  Serial.println("Reading CO2...");
  Serial.println();
}

void loop() {

  int co2 = sensor_S8->get_co2();

  if (co2 > 0) {
    Serial.print("CO2: ");
    Serial.print(co2);
    Serial.println(" ppm");
  } else {
    Serial.println("Failed to read CO2");
  }

  delay(2000);
}
