import socket
import struct
import csv
import json
import os
import time
import threading
from collections import deque
from array import array
import sounddevice as sd
from flask import Flask, request, jsonify

# ---------- Config ----------
SAMPLE_RATE = 8000               # analog sampling rate 8 kHz
PLAY_RATE = 48000                # Macs handle 48 kHz reliably
UPSAMPLE = PLAY_RATE // SAMPLE_RATE
PORT = 5005
WEB_PORT = 5000                  # avoids macOS AirPlay conflict on port 5000
MAX_GAIN = 100                   # cap so silence doesn't become loud hiss

PKT_DATA = 0
PKT_END = 1
PKT_SENSOR = 2

LOG_CSV = True
CSV_PATH = "sensor_log.csv"
THRESHOLDS_PATH = "thresholds.json"
TEMP_INVALID = -32768            # INT16_MIN sent when the DS18B20 has no reading

# ---------- Default Threshold Config ----------
DEFAULT_THRESHOLDS = {
    "temp": {"name": "Temperature", "warn": 30.0,   "crit": 38.0,   "unit": "°C",    "color": "#f97316"},
    "co2":  {"name": "CO₂ Level",   "warn": 1000.0, "crit": 2000.0, "unit": "ppm",   "color": "#6366f1"},
    "pm1":  {"name": "Dust PM 1.0", "warn": 15.0,   "crit": 35.0,   "unit": "µg/m³", "color": "#0ea5e9"},
    "pm25": {"name": "Dust PM 2.5", "warn": 35.0,   "crit": 75.0,   "unit": "µg/m³", "color": "#14b8a6"},
    "pm10": {"name": "Dust PM 10",  "warn": 50.0,   "crit": 150.0,  "unit": "µg/m³", "color": "#e11d48"},
}

threshold_lock = threading.Lock()


def load_thresholds():
    with threshold_lock:
        if os.path.exists(THRESHOLDS_PATH):
            try:
                with open(THRESHOLDS_PATH, "r") as f:
                    data = json.load(f)
                for k, v in DEFAULT_THRESHOLDS.items():
                    if k not in data:
                        data[k] = v.copy()
                    elif "color" not in data[k]:
                        data[k]["color"] = v["color"]
                return data
            except Exception:
                pass
        return {k: v.copy() for k, v in DEFAULT_THRESHOLDS.items()}


def save_thresholds(data):
    with threshold_lock:
        with open(THRESHOLDS_PATH, "w") as f:
            json.dump(data, f, indent=2)


THRESHOLDS = load_thresholds()

# ---------- Shared State ----------
last_sensor = {}
play_lock = threading.Lock()     # prevents overlapping playback
csv_lock = threading.Lock()      # prevents simultaneous read/write on CSV

ptt_lock = threading.Lock()
ptt_state = {
    "status": "idle",            # "idle" | "receiving" | "playing"
    "active_chunks": 0,
    "last": None,                # most recent transmission summary dict
}
ptt_history = deque(maxlen=10)   # last 10 PTT transmissions

# ---------- CSV Setup ----------
csv_file = None
csv_writer = None
if LOG_CSV:
    with csv_lock:
        new_file = not os.path.exists(CSV_PATH)
        csv_file = open(CSV_PATH, "a", newline="")
        csv_writer = csv.writer(csv_file)
        if new_file:
            csv_writer.writerow(["time", "seq", "pm1_0", "pm2_5", "pm4_0", "pm10", "temp_c", "co2"])
            csv_file.flush()

# ---------- Terminal Table ----------
HEADER = f"{'Time':<9} {'Seq':>6} | {'PM1.0':>6} {'PM2.5':>6} {'PM4.0':>6} {'PM10':>6} | {'Temp':>9} {'CO2':>8}"
SEPARATOR = "-" * len(HEADER)
rows_printed = 0


def print_header():
    print(SEPARATOR)
    print(HEADER + "   (PM in ug/m3, CO2 in ppm)")
    print(SEPARATOR, flush=True)


def handle_sensor(data):
    global rows_printed

    # Packet: [type][seq lo][seq hi] + pm1,pm25,pm4,pm10 (uint16) + temp*100 (int16) + co2 (uint16) -> 3 + 12 bytes
    if len(data) < 3 + 12:
        print(f"Short sensor packet ({len(data)} bytes), ignored", flush=True)
        return

    seq = data[1] | (data[2] << 8)
    pm1, pm25, pm4, pm10, t100, co2 = struct.unpack("<HHHHhH", data[3:15])
    temp = None if t100 == TEMP_INVALID else t100 / 100.0

    last_sensor.update(seq=seq, pm1=pm1, pm25=pm25, pm4=pm4, pm10=pm10, temp=temp, co2=co2)

    if rows_printed and rows_printed % 20 == 0:
        print_header()

    temp_str = f"{temp:.2f} C" if temp is not None else "n/a"
    co2_str = f"{co2} ppm"
    now = time.strftime("%H:%M:%S")
    print(f"{now:<9} {seq:>6} | {pm1:>6} {pm25:>6} {pm4:>6} {pm10:>6} | {temp_str:>9} {co2_str:>8}", flush=True)
    rows_printed += 1

    if csv_writer:
        with csv_lock:
            csv_writer.writerow([
                time.strftime("%Y-%m-%d %H:%M:%S"),
                seq,
                pm1,
                pm25,
                pm4,
                pm10,
                "" if temp is None else f"{temp:.2f}",
                co2,
            ])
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
            with ptt_lock:
                ptt_state["status"] = "idle"
                ptt_state["active_chunks"] = 0
            return

        mean = sum(s) / len(s)                   # remove MAX4466 DC bias
        centered = [v - mean for v in s]
        peak = max(abs(v) for v in centered) or 1
        gain = min(30000 / peak, MAX_GAIN)
        duration = len(s) / SAMPLE_RATE

        record = {
            "time": time.strftime("%H:%M:%S"),
            "duration": round(duration, 1),
            "samples": len(s),
            "gain": round(gain, 1),
            "peak": int(peak),
            "lost": len(missing),
            "expected": expected,
        }
        with ptt_lock:
            ptt_state["status"] = "playing"
            ptt_state["active_chunks"] = 0
            ptt_state["last"] = record
            ptt_history.appendleft(record)

        print(f"[audio] samples={len(s)} min={min(s)} max={max(s)} peak={peak:.0f} gain={gain:.1f}",
              flush=True)

        out = array("h")
        for v in centered:
            x = max(-32768, min(32767, int(v * gain)))
            out.extend([x] * UPSAMPLE)           # 8 kHz -> 48 kHz

        print(f"[audio] Playing {duration:.1f}s", flush=True)
        try:
            with sd.RawOutputStream(samplerate=PLAY_RATE, channels=1, dtype="int16") as stream:
                stream.write(out.tobytes())
        finally:
            with ptt_lock:
                ptt_state["status"] = "idle"


def udp_listener():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
    sock.bind(("0.0.0.0", PORT))

    print("Output device:", sd.query_devices(kind="output")["name"])
    print(f"Listening on UDP {PORT} ...")
    print(f"Dashboard available at http://127.0.0.1:{WEB_PORT}\n", flush=True)
    print_header()

    chunks = {}
    try:
        while True:
            data, addr = sock.recvfrom(2048)
            if len(data) < 3:
                continue

            ptype = data[0]
            seq = data[1] | (data[2] << 8)

            if ptype == PKT_DATA:
                chunks[seq] = data[3:]
                with ptt_lock:
                    if ptt_state["status"] != "playing":
                        ptt_state["status"] = "receiving"
                    ptt_state["active_chunks"] = len(chunks)
            elif ptype == PKT_END and chunks:
                expected = data[3] | (data[4] << 8) if len(data) >= 5 else len(chunks)
                threading.Thread(target=play, args=(chunks, expected), daemon=True).start()
                chunks = {}
            elif ptype == PKT_SENSOR:
                handle_sensor(data)
    finally:
        sock.close()


# ---------- Flask Web Dashboard ----------
app = Flask(__name__)


@app.route("/ptt_status")
def ptt_status_api():
    with ptt_lock:
        return jsonify({
            "status": ptt_state["status"],
            "active_chunks": ptt_state["active_chunks"],
            "last": ptt_state["last"],
            "history": list(ptt_history),
        })


def get_stats(data_list):
    if not data_list:
        return 0.0, 0.0, 0.0
    return min(data_list), max(data_list), sum(data_list) / len(data_list)


def evaluate_status(val, key):
    if val is None:
        return "na", "N/A"
    t = THRESHOLDS[key]
    if val >= t["crit"]:
        return "crit", "CRITICAL"
    elif val >= t["warn"]:
        return "warn", "WARNING"
    return "ok", "NORMAL"


def bar_percent(val, key):
    if val is None:
        return 0
    crit = THRESHOLDS[key]["crit"]
    if crit <= 0:
        return 0
    return max(0, min(100, int(round((val / crit) * 100))))


BASE_STYLE = """
    * { box-sizing: border-box; }
    body {
        margin: 0;
        padding: 28px;
        background: #eef1f5;
        color: #1e293b;
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
    }
    .shell {
        max-width: 1180px;
        margin: 0 auto;
        background: #ffffff;
        border-radius: 18px;
        box-shadow: 0 12px 40px rgba(15, 23, 42, 0.06);
        padding: 20px 34px 36px;
    }
    .navbar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding-bottom: 16px;
        border-bottom: 1px solid #f1f5f9;
        margin-bottom: 24px;
    }
    .brand {
        display: flex;
        align-items: center;
        gap: 10px;
        font-size: 20px;
        font-weight: 700;
        color: #1e293b;
        text-decoration: none;
    }
    .brand-icon {
        width: 30px;
        height: 30px;
        border-radius: 9px;
        background: linear-gradient(135deg, #4f80e1, #38bdf8);
        display: flex;
        align-items: center;
        justify-content: center;
        color: #fff;
        font-size: 15px;
        font-weight: 800;
    }
    .nav-tabs {
        display: flex;
        gap: 28px;
        font-size: 14px;
        font-weight: 500;
    }
    .nav-tabs a {
        text-decoration: none;
        color: #94a3b8;
        padding-bottom: 6px;
        border-bottom: 2px solid transparent;
    }
    .nav-tabs a.active {
        color: #1e293b;
        font-weight: 600;
        border-bottom-color: #4f80e1;
    }
    .nav-meta {
        display: flex;
        align-items: center;
        gap: 12px;
        font-size: 13px;
        color: #64748b;
    }
    .nav-meta b { color: #334155; }
    .ptt-badge {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 4px 10px;
        border-radius: 999px;
        font-size: 11px;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.4px;
        background: #f1f5f9;
        color: #64748b;
    }
    .ptt-dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background: #94a3b8;
    }
    .ptt-badge.receiving { background: #fef2f2; color: #dc2626; }
    .ptt-badge.receiving .ptt-dot { background: #dc2626; }
    .ptt-badge.playing { background: #eff6ff; color: #2563eb; }
    .ptt-badge.playing .ptt-dot { background: #2563eb; }
"""


@app.route("/")
def home():
    error_style = (
        "background: #f5f7fa; color: #334155; "
        "font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; "
        "text-align: center; padding-top: 20%;"
    )
    if not os.path.exists(CSV_PATH):
        return f"<body style='{error_style}'><h2>No data found. Start the UDP receiver to begin logging.</h2></body>"

    valid_rows = []
    with csv_lock:
        with open(CSV_PATH, "r") as file:
            reader = csv.reader(file)
            for row in reader:
                if row and row[0] != "time":
                    valid_rows.append(row)

    if not valid_rows:
        return f"<body style='{error_style}'><h2>Waiting for sensor data...</h2></body>"

    # CSV Columns: time(0), seq(1), pm1_0(2), pm2_5(3), pm4_0(4), pm10(5), temp_c(6), co2(7)
    try:
        temp_all = [float(r[6]) for r in valid_rows if len(r) > 6 and r[6].strip()]
        pm25_all = [float(r[3]) for r in valid_rows if len(r) > 3 and r[3].strip()]
        pm1_all  = [float(r[2]) for r in valid_rows if len(r) > 2 and r[2].strip()]
        pm10_all = [float(r[5]) for r in valid_rows if len(r) > 5 and r[5].strip()]
        co2_all  = [float(r[7]) for r in valid_rows if len(r) > 7 and r[7].strip()]
    except Exception:
        temp_all, pm25_all, pm1_all, pm10_all, co2_all = [], [], [], [], []

    t_min, t_max, t_avg       = get_stats(temp_all)
    p25_min, p25_max, p25_avg = get_stats(pm25_all)
    p1_min, p1_max, p1_avg    = get_stats(pm1_all)
    p10_min, p10_max, p10_avg = get_stats(pm10_all)
    co2_min, co2_max, co2_avg = get_stats(co2_all)

    last_row = valid_rows[-1]
    time_val = last_row[0]
    date_part = time_val.split(" ")[0] if " " in time_val else time_val
    seq_val  = last_row[1]

    pm1_num  = float(last_row[2]) if len(last_row) > 2 and last_row[2].strip() else 0.0
    pm25_num = float(last_row[3]) if len(last_row) > 3 and last_row[3].strip() else 0.0
    pm10_num = float(last_row[5]) if len(last_row) > 5 and last_row[5].strip() else 0.0
    temp_num = float(last_row[6]) if len(last_row) > 6 and last_row[6].strip() else None
    co2_num  = float(last_row[7]) if len(last_row) > 7 and last_row[7].strip() else 0.0

    temp_disp = f"{temp_num:+.0f}°" if temp_num is not None else "n/a"

    # Evaluate threshold statuses
    statuses = [
        evaluate_status(temp_num, "temp")[0],
        evaluate_status(co2_num, "co2")[0],
        evaluate_status(pm25_num, "pm25")[0],
        evaluate_status(pm1_num, "pm1")[0],
        evaluate_status(pm10_num, "pm10")[0],
    ]
    total_sensors = len(statuses)
    ok_count   = statuses.count("ok")
    warn_count = statuses.count("warn")
    crit_count = statuses.count("crit")

    ok_pct   = int(round((ok_count / total_sensors) * 100))
    warn_pct = int(round((warn_count / total_sensors) * 100))
    crit_pct = int(round((crit_count / total_sensors) * 100))

    s_temp, l_temp = evaluate_status(temp_num, "temp")
    s_co2,  l_co2  = evaluate_status(co2_num, "co2")
    s_pm25, l_pm25 = evaluate_status(pm25_num, "pm25")
    s_pm1,  l_pm1  = evaluate_status(pm1_num, "pm1")
    s_pm10, l_pm10 = evaluate_status(pm10_num, "pm10")

    b_temp = bar_percent(temp_num, "temp")
    b_co2  = bar_percent(co2_num, "co2")
    b_pm25 = bar_percent(pm25_num, "pm25")
    b_pm1  = bar_percent(pm1_num, "pm1")
    b_pm10 = bar_percent(pm10_num, "pm10")

    c_temp = THRESHOLDS["temp"]["color"]
    c_co2  = THRESHOLDS["co2"]["color"]
    c_pm25 = THRESHOLDS["pm25"]["color"]
    c_pm1  = THRESHOLDS["pm1"]["color"]
    c_pm10 = THRESHOLDS["pm10"]["color"]

    # PTT initial HTML
    with ptt_lock:
        cur_ptt_status = ptt_state["status"]
        cur_ptt_last = ptt_state["last"]
        cur_ptt_hist = list(ptt_history)

    if cur_ptt_last:
        ptt_last_html = (
            f"Last: <b>{cur_ptt_last['time']}</b> • "
            f"{cur_ptt_last['duration']}s • "
            f"Gain {cur_ptt_last['gain']}x • "
            f"Lost {cur_ptt_last['lost']}/{cur_ptt_last['expected']}"
        )
    else:
        ptt_last_html = "No PTT transmissions received yet."

    ptt_rows_html = ""
    for rec in cur_ptt_hist:
        loss_cls = "loss-warn" if rec["lost"] > 0 else "loss-ok"
        ptt_rows_html += (
            f"<tr>"
            f"<td>{rec['time']}</td>"
            f"<td>{rec['duration']}s</td>"
            f"<td>{rec['samples']}</td>"
            f"<td>{rec['gain']}x</td>"
            f"<td class='{loss_cls}'>{rec['lost']} / {rec['expected']}</td>"
            f"</tr>"
        )
    if not ptt_rows_html:
        ptt_rows_html = "<tr><td colspan='5' style='text-align:center;color:#94a3b8;'>Waiting for audio packets on UDP 5005...</td></tr>"

    # Chart data (last 18 samples for ALL 5 sensors)
    chart_rows = valid_rows[-18:]
    times_list = [r[0].split(" ")[-1][:5] for r in chart_rows]
    temp_list  = [float(r[6]) if len(r) > 6 and r[6].strip() else 0 for r in chart_rows]
    co2_list   = [float(r[7]) if len(r) > 7 and r[7].strip() else 0 for r in chart_rows]
    pm1_list   = [float(r[2]) if len(r) > 2 and r[2].strip() else 0 for r in chart_rows]
    pm25_list  = [float(r[3]) if len(r) > 3 and r[3].strip() else 0 for r in chart_rows]
    pm10_list  = [float(r[5]) if len(r) > 5 and r[5].strip() else 0 for r in chart_rows]

    html_page = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta http-equiv="refresh" content="5">
        <title>MineNode | Environmental Monitor</title>
        <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
        <style>
            {BASE_STYLE}
            .section-head {{
                display: flex;
                align-items: baseline;
                justify-content: space-between;
                margin-bottom: 14px;
            }}
            .section-head-left {{
                display: flex;
                align-items: baseline;
                gap: 10px;
            }}
            .section-head h2 {{
                margin: 0;
                font-size: 18px;
                font-weight: 700;
                color: #1e293b;
            }}
            .section-head span {{
                font-size: 13px;
                color: #94a3b8;
            }}
            .edit-link {{
                font-size: 12px;
                font-weight: 600;
                color: #4f80e1;
                text-decoration: none;
                padding: 5px 12px;
                border-radius: 8px;
                background: #eff6ff;
            }}
            .edit-link:hover {{ background: #dbeafe; }}

            .status-row {{
                display: grid;
                grid-template-columns: repeat(3, 1fr);
                gap: 18px;
                margin-bottom: 24px;
            }}
            .status-card {{
                background: #ffffff;
                border: 1px solid #e2e8f0;
                border-radius: 12px;
                padding: 16px 20px;
                box-shadow: 0 2px 10px rgba(15, 23, 42, 0.03);
            }}
            .status-top {{
                display: flex;
                align-items: center;
                justify-content: space-between;
                margin-bottom: 14px;
            }}
            .status-left {{
                display: flex;
                align-items: center;
                gap: 12px;
            }}
            .s-icon {{
                width: 40px;
                height: 40px;
                border-radius: 10px;
                display: flex;
                align-items: center;
                justify-content: center;
                color: #fff;
                font-size: 18px;
                font-weight: 700;
            }}
            .s-icon.ok   {{ background: #65b35d; }}
            .s-icon.warn {{ background: #f39c42; }}
            .s-icon.crit {{ background: #d64541; }}
            .s-label {{
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 0.6px;
                text-transform: uppercase;
            }}
            .s-label.ok   {{ color: #65b35d; }}
            .s-label.warn {{ color: #f39c42; }}
            .s-label.crit {{ color: #d64541; }}
            .s-count {{
                font-size: 30px;
                font-weight: 500;
                color: #1e293b;
            }}
            .progress-row {{
                display: flex;
                align-items: center;
                gap: 10px;
            }}
            .progress-track {{
                flex: 1;
                height: 3px;
                background: #e2e8f0;
                border-radius: 3px;
                overflow: hidden;
            }}
            .progress-fill {{ height: 100%; border-radius: 3px; }}
            .progress-fill.ok   {{ background: #65b35d; }}
            .progress-fill.warn {{ background: #f39c42; }}
            .progress-fill.crit {{ background: #d64541; }}
            .progress-pct {{
                font-size: 11px;
                color: #94a3b8;
                min-width: 28px;
                text-align: right;
            }}

            .hero-banner {{
                background: linear-gradient(120deg, #5680d4 0%, #6890de 100%);
                border-radius: 14px;
                padding: 26px 32px;
                color: #ffffff;
                display: grid;
                grid-template-columns: 220px 1fr;
                gap: 24px;
                align-items: center;
                margin-bottom: 30px;
                box-shadow: 0 8px 24px rgba(86, 128, 212, 0.25);
            }}
            .hero-left {{ text-align: center; }}
            .hero-temp {{
                font-size: 60px;
                font-weight: 300;
                line-height: 1;
                margin-bottom: 8px;
            }}
            .hero-sub {{
                font-size: 11px;
                letter-spacing: 1px;
                text-transform: uppercase;
                opacity: 0.9;
                margin-bottom: 4px;
            }}
            .hero-date {{ font-size: 13px; opacity: 0.85; }}
            .hero-chart {{ height: 210px; position: relative; }}

            .cards-grid {{
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
                gap: 22px 18px;
                margin-top: 22px;
                margin-bottom: 30px;
            }}
            .param-card {{
                position: relative;
                background: #ffffff;
                border: 1px solid #e2e8f0;
                border-radius: 12px;
                padding: 34px 18px 14px;
                text-align: center;
                box-shadow: 0 2px 10px rgba(15, 23, 42, 0.03);
            }}
            .floating-badge {{
                position: absolute;
                top: -18px;
                left: 50%;
                transform: translateX(-50%);
                width: 44px;
                height: 44px;
                border-radius: 50%;
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: 11px;
                font-weight: 700;
                color: #ffffff;
                box-shadow: 0 4px 10px rgba(0, 0, 0, 0.14);
            }}

            .param-value {{
                font-size: 36px;
                font-weight: 300;
                color: #1e293b;
                margin-bottom: 2px;
            }}
            .param-unit {{ font-size: 13px; color: #94a3b8; }}
            .param-limit {{ font-size: 11px; color: #94a3b8; margin-bottom: 10px; }}

            .sensor-bar-wrap {{ margin: 0 0 14px; }}
            .sensor-bar-track {{
                width: 100%;
                height: 6px;
                background: #f1f5f9;
                border-radius: 999px;
                overflow: hidden;
            }}
            .sensor-bar-fill {{
                height: 100%;
                border-radius: 999px;
                transition: width 0.3s ease;
            }}
            .sensor-bar-label {{
                display: flex;
                justify-content: space-between;
                font-size: 10px;
                color: #94a3b8;
                margin-top: 4px;
            }}

            .param-footer {{
                display: flex;
                justify-content: space-between;
                align-items: center;
                border-top: 1px solid #f1f5f9;
                padding-top: 10px;
                font-size: 12px;
            }}
            .param-name {{ font-weight: 600; color: #1e293b; }}
            .param-stats {{ font-size: 11px; color: #94a3b8; }}
            .status-pill {{
                font-size: 10px;
                font-weight: 700;
                padding: 2px 7px;
                border-radius: 999px;
            }}
            .status-pill.ok   {{ background: #e8f5e9; color: #43a047; }}
            .status-pill.warn {{ background: #fff3e0; color: #ef6c00; }}
            .status-pill.crit {{ background: #ffebee; color: #e53935; }}
            .status-pill.na   {{ background: #f1f5f9; color: #64748b; }}

            /* PTT Panel */
            .ptt-panel {{
                background: #f8fafc;
                border: 1px solid #e2e8f0;
                border-radius: 12px;
                padding: 18px 22px;
            }}
            .ptt-summary {{
                font-size: 13px;
                color: #475569;
                margin-bottom: 12px;
            }}
            .ptt-table {{
                width: 100%;
                border-collapse: collapse;
                font-size: 12px;
            }}
            .ptt-table th {{
                text-align: left;
                color: #94a3b8;
                font-weight: 600;
                text-transform: uppercase;
                font-size: 11px;
                padding: 6px 8px;
                border-bottom: 1px solid #e2e8f0;
            }}
            .ptt-table td {{
                padding: 8px;
                border-bottom: 1px solid #f1f5f9;
                color: #334155;
            }}
            .loss-ok {{ color: #16a34a; font-weight: 600; }}
            .loss-warn {{ color: #dc2626; font-weight: 600; }}

            @media (max-width: 820px) {{
                .status-row {{ grid-template-columns: 1fr; }}
                .hero-banner {{ grid-template-columns: 1fr; }}
                .nav-tabs {{ display: none; }}
            }}
        </style>
    </head>
    <body>
        <div class="shell">
            <div class="navbar">
                <a class="brand" href="/">
                    <div class="brand-icon">M</div>
                    <span>MineNode</span>
                </a>
                <div class="nav-tabs">
                    <a class="active" href="/">Dashboard</a>
                    <a href="/thresholds">Thresholds</a>
                </div>
                <div class="nav-meta">
                    <span id="pttBadge" class="ptt-badge {cur_ptt_status}">
                        <span class="ptt-dot"></span>
                        <span id="pttText">PTT: {cur_ptt_status}</span>
                    </span>
                    <span>Seq <b>#{seq_val}</b>  •  {time_val}</span>
                </div>
            </div>

            <div class="section-head">
                <div class="section-head-left">
                    <h2>Sensors</h2>
                    <span>{total_sensors} active channels</span>
                </div>
                <a class="edit-link" href="/thresholds">Edit Thresholds</a>
            </div>
            <div class="status-row">
                <div class="status-card">
                    <div class="status-top">
                        <div class="status-left">
                            <div class="s-icon ok">✓</div>
                            <div class="s-label ok">• Normal</div>
                        </div>
                        <div class="s-count">{ok_count}</div>
                    </div>
                    <div class="progress-row">
                        <div class="progress-track"><div class="progress-fill ok" style="width:{ok_pct}%"></div></div>
                        <div class="progress-pct">{ok_pct}%</div>
                    </div>
                </div>

                <div class="status-card">
                    <div class="status-top">
                        <div class="status-left">
                            <div class="s-icon warn">!</div>
                            <div class="s-label warn">• Warning</div>
                        </div>
                        <div class="s-count">{warn_count}</div>
                    </div>
                    <div class="progress-row">
                        <div class="progress-track"><div class="progress-fill warn" style="width:{warn_pct}%"></div></div>
                        <div class="progress-pct">{warn_pct}%</div>
                    </div>
                </div>

                <div class="status-card">
                    <div class="status-top">
                        <div class="status-left">
                            <div class="s-icon crit">▲</div>
                            <div class="s-label crit">• Critical</div>
                        </div>
                        <div class="s-count">{crit_count}</div>
                    </div>
                    <div class="progress-row">
                        <div class="progress-track"><div class="progress-fill crit" style="width:{crit_pct}%"></div></div>
                        <div class="progress-pct">{crit_pct}%</div>
                    </div>
                </div>
            </div>

            <div class="hero-banner">
                <div class="hero-left">
                    <div class="hero-temp">{temp_disp}</div>
                    <div class="hero-sub">Current Temperature</div>
                    <div class="hero-date">{date_part}</div>
                </div>
                <div class="hero-chart">
                    <canvas id="heroChart"></canvas>
                </div>
            </div>

            <div class="section-head">
                <div class="section-head-left">
                    <h2>Parameters</h2>
                    <span>5 monitored metrics</span>
                </div>
            </div>
            <div class="cards-grid">
                <div class="param-card">
                    <div class="floating-badge" style="background:{c_temp};">{THRESHOLDS['temp']['warn']:.0f}°</div>
                    <div class="param-value">{temp_num if temp_num is not None else 'n/a'}<span class="param-unit"> °C</span></div>
                    <div class="param-limit">Warn {THRESHOLDS['temp']['warn']:g} • Crit {THRESHOLDS['temp']['crit']:g}</div>
                    <div class="sensor-bar-wrap">
                        <div class="sensor-bar-track">
                            <div class="sensor-bar-fill" style="width:{b_temp}%; background:{c_temp};"></div>
                        </div>
                        <div class="sensor-bar-label"><span>0</span><span>{b_temp}% of crit</span></div>
                    </div>
                    <div class="param-footer">
                        <div>
                            <div class="param-name">Temperature</div>
                            <div class="param-stats">{t_min:.1f} / {t_avg:.1f} / {t_max:.1f}</div>
                        </div>
                        <span class="status-pill {s_temp}">{l_temp}</span>
                    </div>
                </div>

                <div class="param-card">
                    <div class="floating-badge" style="background:{c_co2};">{THRESHOLDS['co2']['warn']:.0f}</div>
                    <div class="param-value">{co2_num:.0f}<span class="param-unit"> ppm</span></div>
                    <div class="param-limit">Warn {THRESHOLDS['co2']['warn']:g} • Crit {THRESHOLDS['co2']['crit']:g}</div>
                    <div class="sensor-bar-wrap">
                        <div class="sensor-bar-track">
                            <div class="sensor-bar-fill" style="width:{b_co2}%; background:{c_co2};"></div>
                        </div>
                        <div class="sensor-bar-label"><span>0</span><span>{b_co2}% of crit</span></div>
                    </div>
                    <div class="param-footer">
                        <div>
                            <div class="param-name">CO₂ Level</div>
                            <div class="param-stats">{co2_min:.0f} / {co2_avg:.0f} / {co2_max:.0f}</div>
                        </div>
                        <span class="status-pill {s_co2}">{l_co2}</span>
                    </div>
                </div>

                <div class="param-card">
                    <div class="floating-badge" style="background:{c_pm25};">{THRESHOLDS['pm25']['warn']:.0f}</div>
                    <div class="param-value">{pm25_num:.0f}<span class="param-unit"> µg/m³</span></div>
                    <div class="param-limit">Warn {THRESHOLDS['pm25']['warn']:g} • Crit {THRESHOLDS['pm25']['crit']:g}</div>
                    <div class="sensor-bar-wrap">
                        <div class="sensor-bar-track">
                            <div class="sensor-bar-fill" style="width:{b_pm25}%; background:{c_pm25};"></div>
                        </div>
                        <div class="sensor-bar-label"><span>0</span><span>{b_pm25}% of crit</span></div>
                    </div>
                    <div class="param-footer">
                        <div>
                            <div class="param-name">Dust PM 2.5</div>
                            <div class="param-stats">{p25_min:.0f} / {p25_avg:.0f} / {p25_max:.0f}</div>
                        </div>
                        <span class="status-pill {s_pm25}">{l_pm25}</span>
                    </div>
                </div>

                <div class="param-card">
                    <div class="floating-badge" style="background:{c_pm1};">{THRESHOLDS['pm1']['warn']:.0f}</div>
                    <div class="param-value">{pm1_num:.0f}<span class="param-unit"> µg/m³</span></div>
                    <div class="param-limit">Warn {THRESHOLDS['pm1']['warn']:g} • Crit {THRESHOLDS['pm1']['crit']:g}</div>
                    <div class="sensor-bar-wrap">
                        <div class="sensor-bar-track">
                            <div class="sensor-bar-fill" style="width:{b_pm1}%; background:{c_pm1};"></div>
                        </div>
                        <div class="sensor-bar-label"><span>0</span><span>{b_pm1}% of crit</span></div>
                    </div>
                    <div class="param-footer">
                        <div>
                            <div class="param-name">Dust PM 1.0</div>
                            <div class="param-stats">{p1_min:.0f} / {p1_avg:.0f} / {p1_max:.0f}</div>
                        </div>
                        <span class="status-pill {s_pm1}">{l_pm1}</span>
                    </div>
                </div>

                <div class="param-card">
                    <div class="floating-badge" style="background:{c_pm10};">{THRESHOLDS['pm10']['warn']:.0f}</div>
                    <div class="param-value">{pm10_num:.0f}<span class="param-unit"> µg/m³</span></div>
                    <div class="param-limit">Warn {THRESHOLDS['pm10']['warn']:g} • Crit {THRESHOLDS['pm10']['crit']:g}</div>
                    <div class="sensor-bar-wrap">
                        <div class="sensor-bar-track">
                            <div class="sensor-bar-fill" style="width:{b_pm10}%; background:{c_pm10};"></div>
                        </div>
                        <div class="sensor-bar-label"><span>0</span><span>{b_pm10}% of crit</span></div>
                    </div>
                    <div class="param-footer">
                        <div>
                            <div class="param-name">Dust PM 10</div>
                            <div class="param-stats">{p10_min:.0f} / {p10_avg:.0f} / {p10_max:.0f}</div>
                        </div>
                        <span class="status-pill {s_pm10}">{l_pm10}</span>
                    </div>
                </div>
            </div>

            <div class="section-head">
                <div class="section-head-left">
                    <h2>Push-to-Talk Audio</h2>
                    <span>UDP port {PORT} • 8 kHz → 48 kHz</span>
                </div>
            </div>
            <div class="ptt-panel">
                <div id="pttSummary" class="ptt-summary">{ptt_last_html}</div>
                <table class="ptt-table">
                    <thead>
                        <tr>
                            <th>Time</th>
                            <th>Duration</th>
                            <th>Samples</th>
                            <th>Gain</th>
                            <th>Lost / Expected</th>
                        </tr>
                    </thead>
                    <tbody id="pttHistoryBody">
                        {ptt_rows_html}
                    </tbody>
                </table>
            </div>
        </div>

        <script>
            const ctx = document.getElementById('heroChart').getContext('2d');

            new Chart(ctx, {{
                type: 'line',
                data: {{
                    labels: {times_list},
                    datasets: [
                        {{
                            label: 'Temp (°C)',
                            data: {temp_list},
                            borderColor: '{c_temp}',
                            backgroundColor: '{c_temp}',
                            borderWidth: 2.5,
                            pointRadius: 2,
                            tension: 0.35,
                            fill: false,
                            yAxisID: 'y'
                        }},
                        {{
                            label: 'PM 1.0 (µg/m³)',
                            data: {pm1_list},
                            borderColor: '{c_pm1}',
                            backgroundColor: '{c_pm1}',
                            borderWidth: 2,
                            pointRadius: 1.5,
                            tension: 0.35,
                            fill: false,
                            yAxisID: 'y'
                        }},
                        {{
                            label: 'PM 2.5 (µg/m³)',
                            data: {pm25_list},
                            borderColor: '{c_pm25}',
                            backgroundColor: '{c_pm25}',
                            borderWidth: 2,
                            pointRadius: 1.5,
                            tension: 0.35,
                            fill: false,
                            yAxisID: 'y'
                        }},
                        {{
                            label: 'PM 10 (µg/m³)',
                            data: {pm10_list},
                            borderColor: '{c_pm10}',
                            backgroundColor: '{c_pm10}',
                            borderWidth: 2,
                            pointRadius: 1.5,
                            tension: 0.35,
                            fill: false,
                            yAxisID: 'y'
                        }},
                        {{
                            label: 'CO₂ (ppm)',
                            data: {co2_list},
                            borderColor: '#ffffff',
                            backgroundColor: '#ffffff',
                            borderDash: [5, 4],
                            borderWidth: 2,
                            pointRadius: 1.5,
                            tension: 0.35,
                            fill: false,
                            yAxisID: 'y1'
                        }}
                    ]
                }},
                options: {{
                    responsive: true,
                    maintainAspectRatio: false,
                    animation: false,
                    interaction: {{
                        mode: 'index',
                        intersect: false
                    }},
                    plugins: {{
                        legend: {{
                            display: true,
                            position: 'top',
                            align: 'end',
                            labels: {{
                                color: '#ffffff',
                                boxWidth: 12,
                                padding: 10,
                                font: {{ size: 11 }}
                            }}
                        }}
                    }},
                    scales: {{
                        x: {{
                            ticks: {{ color: 'rgba(255,255,255,0.85)', font: {{ size: 11 }} }},
                            grid: {{ display: false }}
                        }},
                        y: {{
                            type: 'linear',
                            position: 'left',
                            title: {{
                                display: true,
                                text: '°C / µg/m³',
                                color: 'rgba(255,255,255,0.85)',
                                font: {{ size: 10 }}
                            }},
                            ticks: {{ color: 'rgba(255,255,255,0.8)', font: {{ size: 10 }} }},
                            grid: {{ color: 'rgba(255,255,255,0.12)' }}
                        }},
                        y1: {{
                            type: 'linear',
                            position: 'right',
                            title: {{
                                display: true,
                                text: 'CO₂ (ppm)',
                                color: 'rgba(255,255,255,0.85)',
                                font: {{ size: 10 }}
                            }},
                            ticks: {{ color: 'rgba(255,255,255,0.8)', font: {{ size: 10 }} }},
                            grid: {{ drawOnChartArea: false }}
                        }}
                    }}
                }}
            }});

            async function pollPtt() {{
                try {{
                    const res = await fetch('/ptt_status');
                    const data = await res.json();
                    const badge = document.getElementById('pttBadge');
                    const text = document.getElementById('pttText');
                    badge.className = 'ptt-badge ' + data.status;
                    text.textContent = data.status === 'receiving'
                        ? `PTT: RX (${{data.active_chunks}} pkts)`
                        : `PTT: ${{data.status}}`;

                    if (data.last) {{
                        document.getElementById('pttSummary').innerHTML =
                            `Last: <b>${{data.last.time}}</b> • ${{data.last.duration}}s • Gain ${{data.last.gain}}x • Lost ${{data.last.lost}}/${{data.last.expected}}`;
                    }}

                    if (data.history && data.history.length > 0) {{
                        document.getElementById('pttHistoryBody').innerHTML = data.history.map(r => {{
                            const cls = r.lost > 0 ? 'loss-warn' : 'loss-ok';
                            return `<tr><td>${{r.time}}</td><td>${{r.duration}}s</td><td>${{r.samples}}</td><td>${{r.gain}}x</td><td class="${{cls}}">${{r.lost}} / ${{r.expected}}</td></tr>`;
                        }}).join('');
                    }}
                }} catch (e) {{}}
            }}
            setInterval(pollPtt, 1000);
        </script>
    </body>
    </html>
    """
    return html_page


@app.route("/thresholds", methods=["GET", "POST"])
def thresholds_page():
    global THRESHOLDS
    saved = False

    if request.method == "POST":
        updated = {k: v.copy() for k, v in THRESHOLDS.items()}
        for key in updated:
            warn_str = request.form.get(f"{key}_warn", "").strip()
            crit_str = request.form.get(f"{key}_crit", "").strip()
            try:
                if warn_str:
                    updated[key]["warn"] = float(warn_str)
                if crit_str:
                    updated[key]["crit"] = float(crit_str)
            except ValueError:
                pass
        THRESHOLDS = updated
        save_thresholds(THRESHOLDS)
        saved = True

    rows_html = ""
    for key, info in THRESHOLDS.items():
        rows_html += f"""
        <tr>
            <td class="label-col">
                <span class="color-dot" style="background:{info['color']};"></span>
                {info['name']} <span class="unit-tag">{info['unit']}</span>
            </td>
            <td><input type="number" step="any" name="{key}_warn" value="{info['warn']:g}" required></td>
            <td><input type="number" step="any" name="{key}_crit" value="{info['crit']:g}" required></td>
        </tr>
        """

    toast_html = (
        '<div class="toast">Thresholds saved and applied to the dashboard.</div>'
        if saved else ""
    )

    return f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <title>MineNode | Edit Thresholds</title>
        <style>
            {BASE_STYLE}
            .form-header {{
                display: flex;
                align-items: center;
                justify-content: space-between;
                margin-bottom: 18px;
            }}
            .form-header h2 {{
                margin: 0;
                font-size: 20px;
                color: #1e293b;
            }}
            .form-header p {{
                margin: 4px 0 0;
                font-size: 13px;
                color: #64748b;
            }}
            .toast {{
                background: #e8f5e9;
                border: 1px solid #c8e6c9;
                color: #2e7d32;
                padding: 12px 16px;
                border-radius: 10px;
                font-size: 13px;
                font-weight: 600;
                margin-bottom: 18px;
            }}
            table {{
                width: 100%;
                border-collapse: collapse;
                margin-bottom: 24px;
            }}
            th {{
                text-align: left;
                font-size: 12px;
                text-transform: uppercase;
                letter-spacing: 0.5px;
                color: #94a3b8;
                padding: 12px 14px;
                border-bottom: 1px solid #e2e8f0;
            }}
            td {{
                padding: 14px;
                border-bottom: 1px solid #f1f5f9;
            }}
            .label-col {{
                font-weight: 600;
                color: #1e293b;
                font-size: 14px;
            }}
            .color-dot {{
                display: inline-block;
                width: 10px;
                height: 10px;
                border-radius: 50%;
                margin-right: 8px;
            }}
            .unit-tag {{
                font-weight: 500;
                font-size: 12px;
                color: #94a3b8;
                margin-left: 6px;
            }}
            input[type="number"] {{
                width: 140px;
                padding: 9px 12px;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                font-size: 14px;
                color: #1e293b;
                outline: none;
            }}
            input[type="number"]:focus {{
                border-color: #4f80e1;
                box-shadow: 0 0 0 3px rgba(79, 128, 225, 0.15);
            }}
            .actions {{
                display: flex;
                gap: 12px;
                align-items: center;
            }}
            .btn-primary {{
                background: #4f80e1;
                color: #ffffff;
                border: none;
                padding: 10px 22px;
                border-radius: 9px;
                font-size: 14px;
                font-weight: 600;
                cursor: pointer;
            }}
            .btn-primary:hover {{ background: #3b6bc7; }}
            .btn-secondary {{
                color: #64748b;
                text-decoration: none;
                font-size: 14px;
                padding: 10px 16px;
                border-radius: 9px;
                background: #f1f5f9;
            }}
            .btn-secondary:hover {{ background: #e2e8f0; }}
        </style>
    </head>
    <body>
        <div class="shell">
            <div class="navbar">
                <a class="brand" href="/">
                    <div class="brand-icon">M</div>
                    <span>MineNode</span>
                </a>
                <div class="nav-tabs">
                    <a href="/">Dashboard</a>
                    <a class="active" href="/thresholds">Thresholds</a>
                </div>
                <div class="nav-meta">Saved to <b>thresholds.json</b></div>
            </div>

            <div class="form-header">
                <div>
                    <h2>Threshold Configuration</h2>
                    <p>Adjust warning and critical limits. Changes take effect immediately on the dashboard.</p>
                </div>
            </div>

            {toast_html}

            <form method="POST" action="/thresholds">
                <table>
                    <thead>
                        <tr>
                            <th>Sensor Parameter</th>
                            <th>Warning Limit</th>
                            <th>Critical Limit</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows_html}
                    </tbody>
                </table>
                <div class="actions">
                    <button type="submit" class="btn-primary">Save Thresholds</button>
                    <a href="/" class="btn-secondary">Back to Dashboard</a>
                </div>
            </form>
        </div>
    </body>
    </html>
    """


if __name__ == "__main__":
    # Start UDP receiver + audio player in a background thread
    udp_thread = threading.Thread(target=udp_listener, daemon=True)
    udp_thread.start()

    try:
        # use_reloader=False prevents Flask from binding UDP port 5005 twice
        app.run(debug=True, use_reloader=False, port=WEB_PORT)
    finally:
        if csv_file:
            csv_file.close()
