#include <Arduino.h>
#include <Wire.h>
#include <SensirionI2cSps30.h>

SensirionI2cSps30 sensor;

char errorMessage[128];

int16_t error;

void printError(int16_t err) {
  if (err == 0) {
    Serial.println("OK");
  } else {
    errorToString(err, errorMessage, sizeof(errorMessage));
    Serial.print(errorMessage);
    Serial.print(" (");
    Serial.print(err);
    Serial.println(")");
  }
}

void setup() {

  Serial.begin(115200);
  delay(3000);

  Serial.println();
  Serial.println("==============================");
  Serial.println("STM32F407 + SPS30 Test");
  Serial.println("==============================");

  Wire.setSDA(PB7);
  Wire.setSCL(PB6);
  Wire.begin();

  delay(1000);

  sensor.begin(Wire, SPS30_I2C_ADDR_69);

  Serial.print("Stop Measurement : ");
  error = sensor.stopMeasurement();
  printError(error);

  delay(500);

  int8_t serialNumber[32] = {0};

  Serial.print("Read Serial : ");
  error = sensor.readSerialNumber(serialNumber, sizeof(serialNumber));

  if (error) {
    printError(error);
  } else {
    Serial.println((char*)serialNumber);
  }

  int8_t productType[16] = {0};

  Serial.print("Read Product : ");
  error = sensor.readProductType(productType, sizeof(productType));

  if (error) {
    printError(error);
  } else {
    Serial.println((char*)productType);
  }

  Serial.print("Start Measurement : ");
  error = sensor.startMeasurement(
      SPS30_OUTPUT_FORMAT_OUTPUT_FORMAT_UINT16);

  printError(error);

  Serial.println("Waiting 5 seconds...");
  delay(5000);
}

void loop() {

  uint16_t ready = 0;

  error = sensor.readDataReadyFlag(ready);

  Serial.print("Ready Flag : ");

  if (error) {
    printError(error);
    delay(1000);
    return;
  }

  Serial.println(ready);

  if (ready == 0) {
    Serial.println("Measurement not ready");
    delay(1000);
    return;
  }

  uint16_t mc1, mc25, mc4, mc10;
  uint16_t nc05, nc1, nc25, nc4, nc10;
  uint16_t size;

  error = sensor.readMeasurementValuesUint16(
      mc1,
      mc25,
      mc4,
      mc10,
      nc05,
      nc1,
      nc25,
      nc4,
      nc10,
      size);

  if (error) {
    Serial.print("Read Error : ");
    printError(error);
  } else {

    Serial.println("----------------------------");

    Serial.print("PM1.0  : ");a
    Serial.println(mc1);

    Serial.print("PM2.5  : ");
    Serial.println(mc25);

    Serial.print("PM4.0  : ");
    Serial.println(mc4);

    Serial.print("PM10   : ");
    Serial.println(mc10);

    Serial.print("Particle Size : ");
    Serial.println(size);

    Serial.println("----------------------------");
  }

  delay(2000);
}
