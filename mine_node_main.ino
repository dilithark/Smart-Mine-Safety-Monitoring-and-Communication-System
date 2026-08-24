#include <Wire.h>
#include <Adafruit_BMP280.h>

// Black F407VE පුවරුවේ I2C1 සඳහා වන නිවැරදි Pins
#define I2C1_SCL PB6
#define I2C1_SDA PB7

Adafruit_BMP280 bmp; // BMP280 Object එකක් සාදා ගැනීම

void setup() {
  // Direct USB Serial (CDC) සන්නිවේදනය ආරම්භ කිරීම
  Serial.begin(115200);
  
  // MacBook එක සමඟ USB සන්නිවේදනය ස්ථාවර වන තෙක් තත්පර කිහිපයක් රැඳී සිටීම
  while (!Serial) {
    delay(10); 
  }

  Serial.println("--- STM32F407VET6 BMP280 Test Starting ---");

  // STM32 හි නිවැරදි I2C Pins මෘදුකාංගයට හඳුන්වා දීම
  Wire.setSCL(I2C1_SCL);
  Wire.setSDA(I2C1_SDA);
  Wire.begin();

  // BMP280 සෙන්සරය I2C මාර්ගයෙන් සම්බන්ධ කිරීම (Default Address එක 0x76 වේ)
  if (!bmp.begin(0x76)) {  
    Serial.println("Error: Could not find a valid BMP280 sensor! Please check your wiring.");
    while (1) {
      delay(100);
    }
  }

  /* Datasheet එකට අනුව සෙන්සරයේ සාමාන්‍ය සැකසුම් (Default Settings) */
  bmp.setSampling(Adafruit_BMP280::MODE_NORMAL,     /* Operating Mode. */
                  Adafruit_BMP280::SAMPLING_X2,     /* Temp. oversampling */
                  Adafruit_BMP280::SAMPLING_X16,    /* Pressure oversampling */
                  Adafruit_BMP280::FILTER_X16,      /* Filtering. */
                  Adafruit_BMP280::STANDBY_MS_500); /* Standby time. */
                  
  Serial.println("BMP280 Sensor Initialized Successfully!");
}

void loop() {
  // සෙන්සරයෙන් දත්ත කියවා Serial Monitor එක වෙත යැවීම
  Serial.print("Temperature : ");
  Serial.print(bmp.readTemperature());
  Serial.println(" *C");

  Serial.print("Pressure    : ");
  Serial.print(bmp.readPressure());
  Serial.println(" Pa");

  // 1013.25 යනු සාමාන්‍ය මුහුදු මට්ටමේ පීඩනයයි (Sea Level Pressure)
  Serial.print("Altitude    : ");
  Serial.print(bmp.readAltitude(1013.25)); 
  Serial.println(" m");

  Serial.println("----------------------------------------");
  
  delay(1500); // සෑම තත්පර 1.5කට වරක්ම දත්ත අලුත් කිරීම
}
