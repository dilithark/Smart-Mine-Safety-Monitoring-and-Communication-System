import socket
import os

UDP_IP = "0.0.0.0"  
UDP_PORT = 50010  

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 65536)
sock.bind((UDP_IP, UDP_PORT))

print("=======================================================")
print(f"  Smart-Mine Safety Receiver Active on Port {UDP_PORT}  ")
print("=======================================================")

audio_buffer = bytearray()
is_audio_collecting = True  

while True:
    data, addr = sock.recvfrom(4096) 
    
    try:
        text_data = data.decode('utf-8').strip()
        
        # සජීවී සෙන්සර් දත්ත ලැබුණු වහාම තිරය මත අඛණ්ඩව මුද්‍රණය කිරීම
        if text_data.startswith("DATA|"):
            print(f"[LIVE REPORT] from Node {addr} -> {text_data.replace('DATA|', '')}")
            audio_buffer.clear()
            
        elif text_data == "AUDIO_END":
            print(f"\n[SUCCESS] Voice File Received Completely! Size: {len(audio_buffer)} bytes.")
            if len(audio_buffer) > 100:
                with open("received_mine_voice.raw", "wb") as f:
                    f.write(audio_buffer)
                print("Playing incoming voice via VLC Media Player...")
                os.system("/Applications/VLC.app/Contents/MacOS/VLC received_mine_voice.raw --demux=rawaud --rawaud-channels=1 --rawaud-samplerate=8000 &")
            audio_buffer.clear() 
            print("Listening for next transmissions...\n")
            
    except UnicodeDecodeError:
        if is_audio_collecting:
            audio_buffer.extend(data)
