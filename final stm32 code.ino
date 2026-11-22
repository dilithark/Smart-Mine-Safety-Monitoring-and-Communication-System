#include <Arduino.h>
#include <SPI.h>
#include <Ethernet.h>
#include <EthernetUdp.h>
#include <Wire.h>
#include <SensirionI2cSps30.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <modbus_crc.h>
#include <s8_uart.h>
#include <utils.h>

// ---------- Pins ----------
#define W5500_CS     PB12
#define MIC_PIN      PA1
#define PTT_PIN      PE3
#define ONE_WIRE_BUS PA0
// SPS30 I2C: SDA = PB7, SCL = PB6
// Connect the ST-Link:- SWDIO → PA13
// - SWCLK → PA14
// - GND → GND
// - 3.3V (if needed for reference)

// ---------- S8 UART Config ----------
#if (defined USE_SOFTWARE_SERIAL || defined ARDUINO_ARCH_RP2040)
  #define S8_RX_PIN PD9         // Rx pin which the S8 Tx pin is attached to (change if it is needed)
  #define S8_TX_PIN PD8         // Tx pin which the S8 Rx pin is attached to (change if it is needed)
#else
  #define S8_UART_PORT  3       // Change UART port if it is needed
#endif

// ---------- Audio ----------
#define SAMPLE_RATE   8000
#define SAMPLE_US     (1000000UL / SAMPLE_RATE)    // 125 us
#define MAX_SECONDS   5
#define MAX_SAMPLES   (SAMPLE_RATE * MAX_SECONDS)  // 40000 samples = 80 KB
#define MIN_SAMPLES   (SAMPLE_RATE / 5)            // ignore taps shorter than 0.2 s

// ---------- Sensors ----------
#define SPS30_PERIOD_MS  2000
#define TEMP_PERIOD_MS   1000
#define TEMP_CONV_MS     800                       // 12-bit conversion needs ~750 ms
#define CO2_PERIOD_MS    1000
#define SEND_SENSORS_UDP 1                         // set to 1 to also send sensor data to the Mac

// ---------- Network ----------
byte mac[] = { 0xDE, 0xAD, 0xBE, 0xEF, 0xFE, 0xED };
IPAddress localIP(192, 168, 1, 10);
IPAddress gateway(192, 168, 1, 100);
IPAddress subnet(255, 255, 255, 0);
IPAddress pcIP(192, 168, 1, 100);    // the Mac

EthernetUDP Udp;
const unsigned int pcPort    = 5005;
const unsigned int localPort = 8888;

// Packet: [type][seq lo][seq hi][payload ...]
#define PKT_DATA   0
#define PKT_END    1
#define PKT_SENSOR 2     // payload: pm1,pm25,pm4,pm10 (uint16 LE), temp x100 (int16 LE), co2 (uint16 LE)
#define SAMPLES_PER_PACKET 256

static uint16_t audioBuf[MAX_SAMPLES];
static uint8_t  pkt[3 + SAMPLES_PER_PACKET * 2];

// ---------- Sensor objects ----------
#ifdef USE_SOFTWARE_SERIAL
  SoftwareSerial S8_serial(S8_RX_PIN, S8_TX_PIN);
#else
  #if defined(ARDUINO_ARCH_RP2040)
    REDIRECT_STDOUT_TO(Serial)
    UART S8_serial(S8_TX_PIN, S8_RX_PIN, NC, NC);
  #else
    HardwareSerial S8_serial(S8_UART_PORT);   
  #endif
#endif

S8_UART *sensor_S8;
S8_sensor sensor;

SensirionI2cSps30 sps30;
OneWire oneWire(ONE_WIRE_BUS);
DallasTemperature ds18(&oneWire);
DeviceAddress tempAddr;

char errorMessage[128];
bool sps30Ok = false;
bool ds18Ok  = false;
bool s8Ok    = false;

uint16_t lastPM1 = 0, lastPM25 = 0, lastPM4 = 0, lastPM10 = 0;
float    lastTemp = NAN;
uint16_t lastCO2  = 0;
uint16_t sensorSeq = 0;

uint32_t lastSpsMs = 0;
uint32_t lastTempReqMs = 0;
uint32_t lastCo2Ms = 0;
bool     tempPending = false;

// ================= Helpers =================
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

void sendPacket(uint8_t type, uint16_t seq, const uint8_t *payload, size_t len)
{
  pkt[0] = type;
  pkt[1] = seq & 0xFF;
  pkt[2] = seq >> 8;

  if (len) memcpy(&pkt[3], payload, len);

  Udp.beginPacket(pcIP, pcPort);
  Udp.write(pkt, 3 + len);
  Udp.endPacket();
}

void sendAudio(uint32_t count)
{
  uint16_t seq = 0;
  uint32_t sent = 0;

  while (sent < count) {
    uint32_t n = count - sent;
    if (n > SAMPLES_PER_PACKET) 
      n = SAMPLES_PER_PACKET;
    sendPacket(PKT_DATA, seq++, (const uint8_t *)&audioBuf[sent], n * 2);
    sent += n;
    delay(2);                        // don't overflow the Mac's receive buffer
  }

  // END marker carries the total packet count so the Mac can detect losses
  uint8_t total[2] = { (uint8_t)(seq & 0xFF), (uint8_t)(seq >> 8) };
  for (int i = 0; i < 3; i++) {
    sendPacket(PKT_END, seq, total, 2);
    delay(5);
  }
}

uint32_t recordAudio()
{
  uint32_t count = 0;
  uint32_t next = micros();

  while (digitalRead(PTT_PIN) == LOW && count < MAX_SAMPLES) {
    while ((int32_t)(micros() - next) < 0) { }
    next += SAMPLE_US;
    audioBuf[count++] = analogRead(MIC_PIN);
  }
  return count;
}

void printStats(uint32_t count)
{
  uint16_t mn = 4095, mx = 0;
  uint64_t sum = 0;
  for (uint32_t i = 0; i < count; i++) {
    if (audioBuf[i] < mn) mn = audioBuf[i];
    if (audioBuf[i] > mx) mx = audioBuf[i];
    sum += audioBuf[i];
  }
  Serial.print("min=");  
  Serial.print(mn);
  Serial.print(" max="); 
  Serial.print(mx);
  Serial.print(" avg=");
  Serial.println((uint32_t)(sum / count));
}

// ================= Sensor init =================
void initS8()
{
  S8_serial.begin(S8_BAUDRATE);
  sensor_S8 = new S8_UART(S8_serial);

  sensor_S8->get_firmware_version(sensor.firm_version);
  int len = strlen(sensor.firm_version);
  if (len == 0) {
    Serial.println("WARNING: SenseAir S8 CO2 sensor not found!");
    return;
  }

  Serial.println(">>> SenseAir S8 NDIR CO2 sensor <<<");
  Serial.print("Firmware version: ");
  Serial.println(sensor.firm_version);
  sensor.sensor_id = sensor_S8->get_sensor_ID();
  Serial.print("Sensor ID: 0x"); 
  printIntToHex(sensor.sensor_id, 4); 
  Serial.println("");

  s8Ok = true;
}

void initSps30()
{
  Wire.setSDA(PB7);
  Wire.setSCL(PB6);
  Wire.begin();
  delay(100);

  sps30.begin(Wire, SPS30_I2C_ADDR_69);

  Serial.print("SPS30 stop measurement : ");
  int16_t err = sps30.stopMeasurement();
  printError(err);
  delay(500);

  int8_t serialNumber[32] = {0};
  Serial.print("SPS30 serial : ");
  err = sps30.readSerialNumber(serialNumber, sizeof(serialNumber));
  
  if (err) printError(err); 
  else Serial.println((char*)serialNumber);

  int8_t productType[16] = {0};
  Serial.print("SPS30 product : ");
  err = sps30.readProductType(productType, sizeof(productType));

  if (err) printError(err); 
  else Serial.println((char*)productType);

  Serial.print("SPS30 start measurement : ");
  err = sps30.startMeasurement(SPS30_OUTPUT_FORMAT_OUTPUT_FORMAT_UINT16);
  printError(err);

  sps30Ok = (err == 0);
}

void initDs18()
{
  ds18.begin();
  int deviceCount = ds18.getDeviceCount();
  Serial.print("DS18B20 sensors found: ");
  Serial.println(deviceCount);

  if (deviceCount == 0) {
    Serial.println("WARNING: No DS18B20 detected");
    return;
  }

  if (ds18.getAddress(tempAddr, 0)) {
    Serial.print("DS18B20 address: ");
    for (uint8_t i = 0; i < 8; i++) {
      if (tempAddr[i] < 16) Serial.print("0");
      Serial.print(tempAddr[i], HEX);
      Serial.print(" ");
    }
    Serial.println();
    ds18.setResolution(tempAddr, 12);
  }

  ds18.setWaitForConversion(false);   // non-blocking so PTT stays responsive
  ds18Ok = true;
}

// ================= Sensor polling (non-blocking) =================
void sendSensorPacket()
{
#if SEND_SENSORS_UDP
  int16_t t100 = isnan(lastTemp) ? INT16_MIN : (int16_t)(lastTemp * 100.0f);
  uint8_t p[12];
  memcpy(&p[0],  &lastPM1,  2);
  memcpy(&p[2],  &lastPM25, 2);
  memcpy(&p[4],  &lastPM4,  2);
  memcpy(&p[6],  &lastPM10, 2);
  memcpy(&p[8],  &t100,     2);
  memcpy(&p[10], &lastCO2,  2);
  sendPacket(PKT_SENSOR, sensorSeq++, p, sizeof(p));
#endif
}

void pollS8()
{
  if (!s8Ok) return;
  if (millis() - lastCo2Ms < CO2_PERIOD_MS) return;
  lastCo2Ms = millis();

  int co2 = sensor_S8->get_co2();
  if (co2 < 0) {
    Serial.print("Error reading CO2: ");
    Serial.println(co2);
  } else {
    lastCO2 = (uint16_t)co2;
    Serial.print("CO2 = ");
    Serial.print(co2);
    Serial.println(" ppm");
  }
}

void pollSps30()
{
  if (!sps30Ok) return;
  if (millis() - lastSpsMs < SPS30_PERIOD_MS) return;
  lastSpsMs = millis();

  uint16_t ready = 0;
  int16_t err = sps30.readDataReadyFlag(ready);
  if (err) {
    Serial.print("SPS30 ready flag error: ");
    printError(err);
    return;
  }
  if (!ready) {
    Serial.println("SPS30 measurement not ready");
    return;
  }

  uint16_t mc1, mc25, mc4, mc10;
  uint16_t nc05, nc1, nc25, nc4, nc10;
  uint16_t size;

  err = sps30.readMeasurementValuesUint16(mc1, mc25, mc4, mc10,
                                          nc05, nc1, nc25, nc4, nc10, size);
  if (err) {
    Serial.print("SPS30 read error: ");
    printError(err);
    return;
  }

  lastPM1 = mc1; lastPM25 = mc25; lastPM4 = mc4; lastPM10 = mc10;

  Serial.println("------------- SPS30 -------------");
  Serial.println("Mass concentration (ug/m3):");
  Serial.print("  PM1.0 : "); Serial.println(mc1);
  Serial.print("  PM2.5 : "); Serial.println(mc25);
  Serial.print("  PM4.0 : "); Serial.println(mc4);
  Serial.print("  PM10  : "); Serial.println(mc10);

  Serial.println("Number concentration (#/cm3):");
  Serial.print("  NC0.5 : "); Serial.println(nc05);
  Serial.print("  NC1.0 : "); Serial.println(nc1);
  Serial.print("  NC2.5 : "); Serial.println(nc25);
  Serial.print("  NC4.0 : "); Serial.println(nc4);
  Serial.print("  NC10  : "); Serial.println(nc10);

  Serial.print("Typical particle size (nm): ");
  Serial.println(size);
  Serial.println("---------------------------------");

  sendSensorPacket();
}

void pollDs18()
{
  if (!ds18Ok) return;

  if (!tempPending) {
    if (millis() - lastTempReqMs >= TEMP_PERIOD_MS) {
      ds18.requestTemperatures();          // returns immediately
      lastTempReqMs = millis();
      tempPending = true;
    }
  } else if (millis() - lastTempReqMs >= TEMP_CONV_MS) {
    float t = ds18.getTempCByIndex(0);
    tempPending = false;

    if (t == DEVICE_DISCONNECTED_C) {
      Serial.println("DS18B20 disconnected!");
      lastTemp = NAN;
    } else {
      lastTemp = t;
      Serial.print("Temperature: ");
      Serial.print(t, 2);
      Serial.println(" C");
    }
  }
}

// ================= Arduino entry points =================
void setup()
{
  Serial.begin(115200);
  int i = 0;
  while (!Serial && i < 50) {
    delay(10);
    i++;
  }

  Serial.println();
  Serial.println("========================================");
  Serial.println("STM32F407 PTT + SPS30 + DS18B20 + S8 CO2");
  Serial.println("========================================");

  pinMode(PTT_PIN, INPUT_PULLUP);
  pinMode(MIC_PIN, INPUT_ANALOG);
  analogReadResolution(12);

  // --- Ethernet / SPI ---
  SPI.setMOSI(PB15);
  SPI.setMISO(PB14);
  SPI.setSCLK(PB13);
  SPI.begin();

  Ethernet.init(W5500_CS);
  Ethernet.begin(mac, localIP, gateway, gateway, subnet);
  delay(1000);

  if (Ethernet.hardwareStatus() == EthernetNoHardware) {
    Serial.println("W5500 not found - check wiring/CS pin");
    while (true) delay(1000);
  }
  Serial.print("Link: ");
  Serial.println(Ethernet.linkStatus() == LinkON ? "ON" : "OFF");
  Serial.print("Local IP: ");
  Serial.println(Ethernet.localIP());

  Udp.begin(localPort);

  // --- Sensors ---
  initS8();
  initSps30();
  initDs18();

  Serial.println("Ready - hold PTT to talk");
  Serial.flush();
}

void loop()
{
  if (digitalRead(PTT_PIN) == LOW) {
    delay(20);                                   // debounce
    if (digitalRead(PTT_PIN) != LOW) return;

    Serial.println("Recording...");
    uint32_t count = recordAudio();
    Serial.print("Recorded samples: ");
    Serial.println(count);

    if (count >= MIN_SAMPLES) {
      printStats(count);
      Serial.println("Sending...");
      sendAudio(count);
      Serial.println("Sent");
    } else {
      Serial.println("Too short, discarded");
    }

    while (digitalRead(PTT_PIN) == LOW) { }      // wait for full release
    delay(20);
    return;
  }

  // Idle: service sensors
  pollS8();
  pollSps30();
  pollDs18();
  delay(10);
}
