#include <SPI.h>
#include <Wire.h>
#include <Ethernet.h>
#include <EthernetUdp.h>
#include <Adafruit_BMP280.h>

// --- SPI3 පින් සැකසුම් (Explicit SPI3 configuration) ---
#define W5500_CS_PIN   PB0   // W5500 Chip Select
#define W5500_MOSI     PB5
#define W5500_MISO     PB4
#define W5500_SCLK     PB3

byte mac[] = { 0xDE, 0xAD, 0xBE, 0xEF, 0xFE, 0xED };
IPAddress ip(192, 168, 1, 50);        // STM32 Static IP
IPAddress myDns(192, 168, 1, 1);       
IPAddress gateway(192, 168, 1, 1);     
IPAddress subnet(255, 255, 255, 0);    
IPAddress targetIP(192, 168, 1, 10);  // MacBook IP
unsigned int targetPort = 50010;      

Adafruit_BMP280 bmp; 
bool bmpFound = false;
EthernetUDP Udp;

unsigned long lastSensorUpdate = 0; 
const unsigned long sensorInterval = 1000; 

// ප්‍රධාන ට්‍රික් එක: බාහිරින් SPI3 Object එකක් නිල වශයෙන් සාදා ගැනීම
SPIClass SPI_3(W5500_MOSI, W5500_MISO, W5500_SCLK);

void setup() {
  Serial.begin(115200);
  delay(2000); 

  Serial.println("\n==============================================");
  Serial.println(">>> STM32 SPI3 Explicit Tester Active <<<");
  Serial.println("==============================================");

  pinMode(W5500_CS_PIN, OUTPUT);
  digitalWrite(W5500_CS_PIN, HIGH);

  // SPI3 බ්ලොක් එක නිල වශයෙන් ආරම්භ කිරීම
  SPI_3.begin(); 

  // --- ඉතා වැදගත්: standard Ethernet library එකට CS pin එක සමඟ SPI3 Object එකෙහි Reference එක ලබා දීම ---
  Ethernet.init(W5500_CS_PIN, &SPI_3); 

  // Hardware Status පරීක්ෂා කිරීම
  EthernetHardwareStatus hw = Ethernet.hardwareStatus();
  Serial.print("[HW DIAGNOSTIC] Hardware status: ");
  if (hw == EthernetNoHardware)   Serial.println("No hardware found!");
  else if (hw == EthernetW5500)   Serial.println("W5500 Detected successfully!");
  else                            Serial.println("Detected Other Ethernet Chip");

  // Ethernet Network එක ආරම්භ කිරීම
  Serial.println("[STATUS] Connecting to Ethernet via SPI3...");
  Ethernet.begin(mac, ip, myDns, gateway, subnet);

  Serial.print("[STATUS] Assigned Local IP: ");
  Serial.println(Ethernet.localIP());

  // UDP Socket එක Port 8888 හරහා ආරම්භ කිරීම
  if (Udp.begin(8888)) {
    Serial.println("[SUCCESS] UDP Socket Active.");
  } else {
    Serial.println("[ERROR] UDP Initialization Failed.");
  }

  // BMP280 Initialize (I2C1 - PB6, PB7)
  Wire.setSCL(PB6); Wire.setSDA(PB7);
  Wire.begin();
  if (bmp.begin(0x76)) {
    bmp.setSampling(Adafruit_BMP280::MODE_NORMAL, Adafruit_BMP280::SAMPLING_X2, 
                    Adafruit_BMP280::SAMPLING_X16, Adafruit_BMP280::FILTER_X16, 
                    Adafruit_BMP280::STANDBY_MS_500);
    bmpFound = true;
    Serial.println("[SUCCESS] BMP280 Sensor Connected.");
  }

  Serial.println("\n>>> Main loop active. Streaming data... <<<");
}

void loop() {
  if (millis() - lastSensorUpdate >= sensorInterval) {
    lastSensorUpdate = millis();

    float temp = 0.0, pres = 0.0, alt = 0.0;
    if (bmpFound) {
      temp = bmp.readTemperature();
      pres = bmp.readPressure();
      alt  = bmp.readAltitude(1013.25);
    }

    String payload = "DATA|Temp:" + String(temp, 2) + "C|Pres:" + String(pres, 0) + "Pa|Alt:" + String(alt, 1) + "m\n";
    Serial.print("[LOCAL SENT] " + payload);

    // MacBook Python Server එක වෙත UDP මඟින් යැවීම
    Udp.beginPacket(targetIP, targetPort);
    Udp.print(payload);
    Udp.endPacket();
  }
}
