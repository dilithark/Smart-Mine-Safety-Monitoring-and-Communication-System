import socket
import struct
import time

UDP_IP = "127.0.0.1" 
UDP_PORT = 50010

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
print(f"Sending fake STM32 binary data to port {UDP_PORT}...")

seq = 1
while True:
    # 1. බොරු සෙන්සර් දත්ත ටිකක් හදාගමු (Dashboard එකේ වෙනස පේන්න අගයන් පොඩ්ඩක් වෙනස් වෙනවා)
    pm1 = 10
    pm25 = 15 + (seq % 5)  
    pm4 = 22
    pm10 = 30
    temp_c = 28.5 + (seq % 3)
    
    # Leader ගේ කෝඩ් එකේ උෂ්ණත්වය 100න් ගුණ කරලා තියෙන නිසා (temp*100) අපිත් එහෙම කරමු
    temp_int = int(temp_c * 100)

    # 2. දත්ත ටික Bytes (Binary) බවට පරිවර්තනය කිරීම (Packing)
    # 2 = PKT_SENSOR
    # <BHHHHHh යනු Leader ගේ කෝඩ් එකේ ඇති "<HHHHh" format එකට ගැලපෙන පැකට් සැකැස්මයි
    message = struct.pack("<BHHHHHh", 2, seq, pm1, pm25, pm4, pm10, temp_int)
    
    # 3. දත්ත යැවීම
    sock.sendto(message, (UDP_IP, UDP_PORT))
    print(f"Sent Packet {seq} -> PM 2.5: {pm25} | Temp: {temp_c}°C")
    
    seq += 1
    time.sleep(5) # තත්පර 5ක් ඉඳලා ඊළඟ දත්තය යවනවා