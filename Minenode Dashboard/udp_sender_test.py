import socket
import struct
import time

UDP_IP = "127.0.0.1" 
UDP_PORT = 50010

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
print(f"Sending fake STM32 binary data to port {UDP_PORT}...")

seq = 1
while True:
    # 1. සෙන්සර් දත්ත සහ අලුතින් CO2 අගය (ppm වලින්) එකතු කරගමු
    pm1 = 10
    pm25 = 15 + (seq % 5)  
    pm4 = 22
    pm10 = 30
    temp_c = 28.5 + (seq % 3)
    co2 = 450 + (seq * 10) % 200  # අනුකරණය කළ CO2 අගය (ppm)
    
    # උෂ්ණත්වය 100න් ගුණ කිරීම (temp * 100)
    temp_int = int(temp_c * 100)

    # 2. දත්ත Bytes (Binary) බවට පරිවර්තනය කිරීම (Packing)
    # <BHHHHHhH යනු PKT_SENSOR(2), seq, pm1, pm25, pm4, pm10, temp, සහ co2 සඳහා වන ආකෘතියයි
    message = struct.pack("<BHHHHHhH", 2, seq, pm1, pm25, pm4, pm10, temp_int, co2)
    
    # 3. දත්ත යැවීම
    sock.sendto(message, (UDP_IP, UDP_PORT))
    print(f"Sent Packet {seq} -> PM 2.5: {pm25} | Temp: {temp_c}°C | CO2: {co2} ppm")
    
    seq += 1
    time.sleep(5) # තත්පර 5කට වතාවක් යැවීම
