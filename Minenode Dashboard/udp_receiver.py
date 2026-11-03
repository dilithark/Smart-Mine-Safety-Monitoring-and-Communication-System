import socket
import struct
import csv
import os
import time
import threading
from array import array
import sounddevice as sd

SAMPLE_RATE = 8000               # analog sampling rate 8 kHz
PLAY_RATE = 48000                # Macs handle 48 kHz reliably
UPSAMPLE = PLAY_RATE // SAMPLE_RATE
PORT = 50010
MAX_GAIN = 100                   # cap so silence doesn't become loud hiss

PKT_DATA = 0
PKT_END = 1
PKT_SENSOR = 2

LOG_CSV = True
CSV_PATH = "sensor_log.csv"
TEMP_INVALID = -32768            # INT16_MIN sent when the DS18B20 has no reading

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
sock.bind(("0.0.0.0", PORT))

print("Output device:", sd.query_devices(kind="output")["name"])
print(f"Listening on UDP {PORT} ...\n", flush=True)

chunks = {}
last_sensor = {}                 # latest reading, handy if you extend this later
play_lock = threading.Lock()     # prevents overlapping playback

# ---------- CSV logging ----------
csv_file = None
csv_writer = None
if LOG_CSV:
    new_file = not os.path.exists(CSV_PATH)
    csv_file = open(CSV_PATH, "a", newline="")
    csv_writer = csv.writer(csv_file)
    if new_file:
        csv_writer.writerow(["time", "seq", "pm1_0", "pm2_5", "pm4_0", "pm10", "temp_c"])
        csv_file.flush()

# ---------- Terminal table ----------
HEADER = f"{'Time':<9} {'Seq':>6} | {'PM1.0':>6} {'PM2.5':>6} {'PM4.0':>6} {'PM10':>6} | {'Temp':>9}"
SEPARATOR = "-" * len(HEADER)
rows_printed = 0


def print_header():
    print(SEPARATOR)
    print(HEADER + "   (PM in ug/m3)")
    print(SEPARATOR, flush=True)


print_header()


def handle_sensor(data):
    global rows_printed

    # Packet: [type][seq lo][seq hi] + pm1,pm25,pm4,pm10 (uint16 LE) + temp*100 (int16 LE)
    if len(data) < 3 + 10:
        print(f"Short sensor packet ({len(data)} bytes), ignored", flush=True)
        return

    seq = data[1] | (data[2] << 8)
    pm1, pm25, pm4, pm10, t100 = struct.unpack("<HHHHh", data[3:13])
    temp = None if t100 == TEMP_INVALID else t100 / 100.0

    last_sensor.update(seq=seq, pm1=pm1, pm25=pm25, pm4=pm4, pm10=pm10, temp=temp)

    # Re-print the header every 20 rows so it stays visible
    if rows_printed and rows_printed % 20 == 0:
        print_header()

    temp_str = f"{temp:.2f} C" if temp is not None else "n/a"
    now = time.strftime("%H:%M:%S")
    print(f"{now:<9} {seq:>6} | {pm1:>6} {pm25:>6} {pm4:>6} {pm10:>6} | {temp_str:>9}", flush=True)
    rows_printed += 1

    if csv_writer:
        csv_writer.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), seq, pm1, pm25, pm4, pm10,
                             "" if temp is None else f"{temp:.2f}"])
        csv_file.flush()


def play(chunks, expected):
    with play_lock:
        missing = [i for i in range(expected) if i not in chunks]
        if missing:
            print(f"[audio] Warning: {len(missing)} of {expected} packets lost", flush=True)

        raw = b"".join(chunks[k] for k in sorted(chunks))
        s = array("H")
        s.frombytes(raw[: len(raw) // 2 * 2])
        if not s:
            print("[audio] No samples", flush=True)
            return

        mean = sum(s) / len(s)                   # remove MAX4466 DC bias
        centered = [v - mean for v in s]
        peak = max(abs(v) for v in centered) or 1
        gain = min(30000 / peak, MAX_GAIN)
        print(f"[audio] samples={len(s)} min={min(s)} max={max(s)} peak={peak:.0f} gain={gain:.1f}",
              flush=True)

        out = array("h")
        for v in centered:
            x = max(-32768, min(32767, int(v * gain)))
            out.extend([x] * UPSAMPLE)           # 8 kHz -> 48 kHz

        print(f"[audio] Playing {len(s) / SAMPLE_RATE:.1f}s", flush=True)
        with sd.RawOutputStream(samplerate=PLAY_RATE, channels=1, dtype="int16") as stream:
            stream.write(out.tobytes())


try:
    while True:
        data, addr = sock.recvfrom(2048)
        if len(data) < 3:
            continue

        ptype = data[0]
        seq = data[1] | (data[2] << 8)

        if ptype == PKT_DATA:
            chunks[seq] = data[3:]
        elif ptype == PKT_END and chunks:
            expected = data[3] | (data[4] << 8) if len(data) >= 5 else len(chunks)
            # play in the background so sensor rows keep printing during playback
            threading.Thread(target=play, args=(chunks, expected), daemon=True).start()
            chunks = {}
        elif ptype == PKT_SENSOR:
            handle_sensor(data)
except KeyboardInterrupt:
    print("\nStopped")
finally:
    if csv_file:
        csv_file.close()
