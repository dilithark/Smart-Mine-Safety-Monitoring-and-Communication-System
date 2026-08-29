import socket
import os

# MacBook එක Listen කර සිටින IP සහ STM32 Code එකෙහි ඇති targetPort එක
UDP_IP = "0.0.0.0"  # සියලුම Active Network Interfaces හරහා දත්ත ලබා ගැනීම
UDP_PORT = 50005

# UDP Socket එකක් නිර්මාණය කිරීම
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind((UDP_IP, UDP_PORT))

print(f"=========================================")
print(f"  Listening for STM32 Data on Port {UDP_PORT}  ")
print(f"=========================================")

audio_buffer = bytearray()
is_audio_collecting = False

while True:
    # STM32 වෙතින් පැමිණෙන පැකට් (Packets) ලබා ගැනීම
    data, addr = sock.recvfrom(1024) 
    
    try:
        # මුලින්ම ලැබෙන පැකට්ටුව Text (සෙන්සර් දත්ත) එකක්දැයි පරීක්ෂා කිරීම
        text_data = data.decode('utf-8').strip()
        
        if text_data.startswith("DATA|"):
            print("\n=========================================")
            print("       STM32 SENSOR DATA RECEIVED        ")
            print("=========================================")
            
            # DATA|Temp:28.50C|Pres:101230Pa වැනි String එක වෙන් කර ලස්සනට පෙන්වීම
            parts = text_data.split("|")
            for part in parts[1:]:
                print(f" [✓] {part}")
            print("=========================================")
            
            # හඬ දත්ත ලබා ගැනීම සඳහා බෆරය සූදානම් කිරීම
            audio_buffer.clear()
            is_audio_collecting = True
            print("Receiving Audio packets...")
            
        elif text_data == "AUDIO_END":
            is_audio_collecting = False
            print("[Success] Audio File Received completely! Saving...")
            
            # පටිගත වූ Raw හඬ 'received_walkie.raw' නමින් සේව් කිරීම
            with open("received_walkie.raw", "wb") as f:
                f.write(audio_buffer)
                
            print("Playing audio via VLC Player...")
            # VLC Player එක CLI හරහා පසුබිමෙන් (Background) ස්වයංක්‍රීයව Play කරවීම
            os.system("/Applications/VLC.app/Contents/MacOS/VLC received_walkie.raw --demux=rawaud --rawaud-channels=1 --rawaud-samplerate=8000 &")
            print("\nReady for next transmission...")
            
    except UnicodeDecodeError:
        # Text එකක් ලෙස Decode කිරීමට නොහැකි නම් ඒවා Raw Audio (Binary) දත්ත වේ
        if is_audio_collecting:
            audio_buffer.extend(data)
