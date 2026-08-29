#include <SPI.h>
#include <SD.h>
#include <Wire.h>
#include <Ethernet.h>
#include <EthernetUdp.h>
#include <Adafruit_BMP280.h>

// --- පින් සැකසුම් (Pin Configurations) ---
#define BUTTON_PIN    PE3  // 3.3V External Push Button (INPUT_PULLDOWN)
#define MIC_PIN       PA1  // MAX4466 Analog Out (ADC1)
#define DUST_ANA_PIN  PA2  // GP2Y1010 Analog Out (ADC2)
#define DUST_LED_PIN  PC4  // GP2Y1010 Infrared LED
#define W5500_CS_PIN  PB0  // W5500 Ethernet Chip Select (SPI3)
#define SD_CS_PIN     PB12 // Onboard Micro SD Slot Chip Select (SPI2)

// --- සෙන්සර් සහ ජාල සැකසුම් (Sensor & Network Setup) ---
Adafruit_BMP280 bmp;
EthernetUDP Udp;
File audioFile;

byte mac[] = { 0xDE, 0xAD, 0xBE, 0xEF, 0xFE, 0xED };
IPAddress ip(192, 168, 1, 50);        // STM32 IP ලිපිනය
IPAddress targetIP(192, 168, 1, 10);  // MacBook IP ලිපිනය
unsigned int targetPort = 50005;      // UDP Transmission Port

// --- කාල පරාසයන් (Timing Variables) ---
const int audioInterval = 125;        // 8kHz Audio Sampling (125us)
unsigned long lastAudioSample = 0;
bool oldButtonState = LOW;
bool isRecording = false;

// Dust Sensor Timing
int samplingTime = 280; 
int deltaTime = 40;     
int sleepTime = 9680;   

// බාහිර SPI3 බ්ලොක් එක නිර්මාණය (W5500 සඳහා)
SPIClass SPI_3(PB5, PB4, PB3); // MOSI, MISO, SCLK

void setup() {
  Serial.begin(115200);
  
  // පින් මෝඩ්ස් සකසා ගැනීම
  pinMode(BUTTON_PIN, INPUT_PULLDOWN); // 3.3V ක්‍රමයට බොත්තම සක්‍ရීය කිරීම
  pinMode(MIC_PIN, INPUT);
  pinMode(DUST_ANA_PIN, INPUT);
  pinMode(DUST_LED_PIN, OUTPUT);
  digitalWrite(DUST_LED_PIN, HIGH); // Sharp Sensor LED Off (Active LOW)

  // 1. BMP280 I2C1 හරහා ආරම්භ කිරීම
  Wire.setSCL(PB6); Wire.setSDA(PB7);
  Wire.begin();
  if (!bmp.begin(0x76)) {
    Serial.println("Warning: BMP280 Not Found!");
  } else {
    bmp.setSampling(Adafruit_BMP280::MODE_NORMAL, Adafruit_BMP280::SAMPLING_X2, 
                    Adafruit_BMP280::SAMPLING_X16, Adafruit_BMP280::FILTER_X16, 
                    Adafruit_BMP280::STANDBY_MS_500);
  }

  // 2. SD Card එක SPI2 හරහා ආරම්භ කිරීම
  SPI2.setMISO(PB14); SPI2.setMOSI(PB15); SPI2.setSCLK(PB13);
  if (!SD.begin(SD_CS_PIN, SPI2)) {
    Serial.println("Error: SD Card Initialization Failed!");
    while (1);
  }

  // 3. W5500 Ethernet එක SPI3 හරහා ආරම්භ කිරීම
  SPI_3.begin();
  Ethernet.init(W5500_CS_PIN);
  Ethernet.begin(mac, ip);
  Udp.begin(8888);

  Serial.println(">>> System 100% Ready. Press Button to Speak <<<");
}

void loop() {
  bool currentButtonState = digitalRead(BUTTON_PIN);

  // --- පියවර 1: බොත්තම ඔබාගෙන සිටින විට හඬ පටිගත කිරීම ---
  if (currentButtonState == HIGH && oldButtonState == LOW && !isRecording) {
    Serial.println("[PTT] Recording Started...");
    SD.remove("voice.raw");
    audioFile = SD.open("voice.raw", FILE_WRITE);
    isRecording = true;
  }

  if (isRecording && currentButtonState == HIGH) {
    if (micros() - lastAudioSample >= audioInterval) {
      lastAudioSample = micros();
      uint8_t sample = analogRead(MIC_PIN) >> 4; // 12-bit ADC අගය 8-bit දක්වා කුඩා කිරීම
      if (audioFile) {
        audioFile.write(sample);
      }
    }
  }

  // --- පියවර 2: බොත්තම අතහැරිය විට සෙන්සර් දත්ත කියවීම සහ ජාලයට යැවීම ---
  if (currentButtonState == LOW && oldButtonState == HIGH && isRecording) {
    Serial.println("[PTT] Released. Processing Data...");
    isRecording = false;
    if (audioFile) audioFile.close();

    // A. BMP280 දත්ත කියවීම [1, 2]
    float temp = bmp.readTemperature(); [2]
    float pres = bmp.readPressure(); [2]

    // B. GP2Y1010 දූවිලි සෙන්සර් දත්ත කියවීම
    digitalWrite(DUST_LED_PIN, LOW); // LED On
    delayMicroseconds(samplingTime);
    int dustAnalog = analogRead(DUST_ANA_PIN);
    delayMicroseconds(deltaTime);
    digitalWrite(DUST_LED_PIN, HIGH); // LED Off
    delayMicroseconds(sleepTime);
    
    float dustVoltage = dustAnalog * (3.3 / 4095.0);
    float dustDensity = 172 * dustVoltage - 0.1;
    if (dustDensity < 0) dustDensity = 0; // Negative අගයන් ඉවත් කිරීම

    // C. සියලුම දත්ත එකම String එකකට සකස් කිරීම
    String sensorDataStr = "DATA|Temp:" + String(temp, 2) + "C|Pres:" + String(pres, 0) + "Pa|Dust:" + String(dustDensity, 2) + "ug/m3\n";
    
    // D. සෙන්සර් දත්ත මුලින්ම MacBook එක වෙත යැවීම
    Udp.beginPacket(targetIP, targetPort);
    Udp.print(sensorDataStr);
    Udp.endPacket();
    Serial.print("Sent: " + sensorDataStr);

    // E. SD කාඩ්පතේ ඇති හඬ ගොනුව (Voice File) UDP මඟින් තල්ලු කිරීම
    Serial.println("Sending Audio File...");
    audioFile = SD.open("voice.raw", FILE_READ);
    if (audioFile) {
      uint8_t sendBuffer[512];
      while (audioFile.available()) {
        int bytesRead = audioFile.read(sendBuffer, 512);
        Udp.beginPacket(targetIP, targetPort);
        Udp.write(sendBuffer, bytesRead);
        Udp.endPacket();
        delay(2); // ජාලය සිරවීම වැළැක්වීමට (Anti-congestion delay)
      }
      audioFile.close();
      
      // අවසාන පණිවිඩය යැවීම
      Udp.beginPacket(targetIP, targetPort);
      Udp.print("AUDIO_END\n");
      Udp.endPacket();
      Serial.println("Audio File Sent Successfully!");
    }
  }

  oldButtonState = currentButtonState;
}
