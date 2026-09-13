/*
 * Sensor Node
 * - Reads BMP280 (temp/pressure) over I2C
 * - Reads PTT button + mic (analog)
 * - Reads an LED-synced ADC pulse (photodiode-style reading)
 * - Sends a UDP packet each loop over the W5500 (SPI)
 */

#include <Adafruit_BMP280.h>
#include <SPI.h>
#include <Wire.h>

// ---------------------------------------------------------------------------
// Pin definitions
// ---------------------------------------------------------------------------
#define LED_PIN    PC4   // LED used for the ADC pulse read
#define ADC_PIN    PA_2  // Photodiode/analog sensor input, sampled around the LED pulse
#define BUTTON_PIN PE_3  // PTT button
#define MIC_PIN    PA_1  // Mic analog input

// I2C (BMP280)
#define I2C_SDA_PIN PB7
#define I2C_SCL_PIN PB6

// ---------------------------------------------------------------------------
// W5500 / SPI configuration
// ---------------------------------------------------------------------------
#define USING_CUSTOM_SPI              true
#define USING_SPI2                    true
#define ETHERNET_GENERIC_USING_SPI2   true
#define SPI_NEW_INITIALIZED           true

#define CUR_PIN_MISO PB4
#define CUR_PIN_MOSI PB5
#define CUR_PIN_SCK  PB3
#define CUR_PIN_SS   PB_0

#define USE_THIS_SS_PIN CUR_PIN_SS

SPIClass SPI_New(CUR_PIN_MOSI, CUR_PIN_MISO, CUR_PIN_SCK); // SPI2 instance

#include <EthernetUdp.h>
#include <Ethernet_Generic.h>

// ---------------------------------------------------------------------------
// Network configuration
// ---------------------------------------------------------------------------
byte mac[]        = { 0xDE, 0xAD, 0xBE, 0xEF, 0xFE, 0xED };
IPAddress nodeIP(192, 168, 1, 177);
IPAddress destIP(192, 168, 1, 100);   // destination PC
unsigned int destPort = 8888;

EthernetUDP udp;
unsigned long packetCounter = 0;

// ---------------------------------------------------------------------------
// Sensors / state
// ---------------------------------------------------------------------------
Adafruit_BMP280 bmp; // I2C

int buttonState = 0;
int micState    = 0;

// ---------------------------------------------------------------------------
// Setup
// ---------------------------------------------------------------------------
void setupSerial()
{
  Serial.begin(9600);
  while (!Serial) delay(100);
}

void setupI2C()
{
  Wire.setSDA(I2C_SDA_PIN);
  Wire.setSCL(I2C_SCL_PIN);
  Wire.begin();
}

void setupEthernet()
{
  Ethernet.init(USE_THIS_SS_PIN);
  Ethernet.begin(mac, nodeIP);

  Serial.print("Node IP: ");
  Serial.println(Ethernet.localIP());

  udp.begin(destPort); // local port this node sends/listens from
}

void setupPins()
{
  pinMode(BUTTON_PIN, INPUT_PULLDOWN);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, HIGH); // idle high between pulses
}

void setupBMP280()
{
  unsigned status = bmp.begin();
  if (!status)
  {
    Serial.println(F("Could not find a valid BMP280 sensor, check wiring or "
                      "try a different address!"));
    Serial.print("SensorID was: 0x");
    Serial.println(bmp.sensorID(), 16);
    Serial.print("        ID of 0xFF probably means a bad address, a BMP 180 or BMP 085\n");
    Serial.print("   ID of 0x56-0x58 represents a BMP 280,\n");
    Serial.print("        ID of 0x60 represents a BME 280.\n");
    Serial.print("        ID of 0x61 represents a BME 680.\n");
    while (1) delay(10);
  }

  /* Default settings from datasheet. */
  bmp.setSampling(Adafruit_BMP280::MODE_NORMAL,     /* Operating Mode. */
                   Adafruit_BMP280::SAMPLING_X2,     /* Temp. oversampling */
                   Adafruit_BMP280::SAMPLING_X16,    /* Pressure oversampling */
                   Adafruit_BMP280::FILTER_X16,      /* Filtering. */
                   Adafruit_BMP280::STANDBY_MS_500); /* Standby time. */
}

void setup()
{
  setupSerial();
  setupI2C();
  setupEthernet();
  setupPins();
  setupBMP280();
}

// ---------------------------------------------------------------------------
// Loop helpers
// ---------------------------------------------------------------------------
void handlePTT()
{
  buttonState = digitalRead(BUTTON_PIN);

  if (buttonState == HIGH)
  {
    Serial.println(F("PTT ON"));
    micState = analogRead(MIC_PIN);
    Serial.print("Mic raw: ");
    Serial.println(micState);
  }
  else
  {
    Serial.println(F("PTT OFF"));
  }
}

void reportEnvironment()
{
  Serial.print(F("Temperature = "));
  Serial.print(bmp.readTemperature());
  Serial.println(" *C");

  Serial.print(F("Pressure = "));
  Serial.print(bmp.readPressure());
  Serial.println(" Pa");

  Serial.println();
}

int readLedSyncedADC()
{
  digitalWrite(LED_PIN, LOW); // LED on
  delayMicroseconds(280);
  int raw = analogRead(ADC_PIN);
  delayMicroseconds(40);
  digitalWrite(LED_PIN, HIGH);

  Serial.print("Raw ADC: ");
  Serial.println(raw);

  return raw;
}

void sendUdpPacket()
{
  udp.beginPacket(destIP, destPort);
  udp.print("Counter: ");
  udp.print(packetCounter);
  udp.endPacket();

  Serial.print("Sent packet #");
  Serial.println(packetCounter);

  packetCounter++;
}

// ---------------------------------------------------------------------------
// Loop
// ---------------------------------------------------------------------------
void loop()
{
  handlePTT();

  reportEnvironment();
  delay(2000);

  readLedSyncedADC();

  sendUdpPacket();

  delay(10);
}
