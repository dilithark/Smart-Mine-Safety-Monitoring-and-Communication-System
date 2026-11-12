from flask import Flask
import csv
import os

app = Flask(__name__)

def get_stats(data_list):
    if not data_list:
        return 0.0, 0.0, 0.0
    return min(data_list), max(data_list), sum(data_list) / len(data_list)

@app.route("/")
def home():
    csv_file_path = "sensor_log.csv"
    
    error_style = "background: #f4f9f6; color: #2d3748; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; text-align: center; padding-top: 20%;"
    if not os.path.exists(csv_file_path):
        return f"<body style='{error_style}'><h1>No data found! Please start the UDP Receiver.</h1></body>"
    
    valid_rows = []
    with open(csv_file_path, "r") as file:
        reader = csv.reader(file)
        for row in reader:
            if row and row[0] != "time": 
                valid_rows.append(row)
                
    if not valid_rows:
        return f"<body style='{error_style}'><h1>Waiting for sensor data...</h1></body>"

    # CSV දත්ත තීරු (Columns): time(0), seq(1), pm1_0(2), pm2_5(3), pm4_0(4), pm10(5), temp_c(6), co2(7)
    try:
        temp_all = [float(r[6]) for r in valid_rows if len(r) > 6 and r[6].strip()]
        pm25_all = [float(r[3]) for r in valid_rows if len(r) > 3 and r[3].strip()]
        pm1_all  = [float(r[2]) for r in valid_rows if len(r) > 2 and r[2].strip()]
        pm10_all = [float(r[5]) for r in valid_rows if len(r) > 5 and r[5].strip()]
        co2_all  = [float(r[7]) for r in valid_rows if len(r) > 7 and r[7].strip()]
    except Exception:
        temp_all, pm25_all, pm1_all, pm10_all, co2_all = [], [], [], [], []

    # Min, Max, Avg ගණනය කිරීම
    t_min, t_max, t_avg     = get_stats(temp_all)
    p25_min, p25_max, p25_avg = get_stats(pm25_all)
    p1_min, p1_max, p1_avg   = get_stats(pm1_all)
    p10_min, p10_max, p10_avg = get_stats(pm10_all)
    co2_min, co2_max, co2_avg = get_stats(co2_all)

    last_row = valid_rows[-1]
    time_val = last_row[0]
    seq_val  = last_row[1]
    pm1_val  = last_row[2]
    pm25_val = last_row[3]
    pm4_val  = last_row[4]
    pm10_val = last_row[5]
    temp_val = last_row[6]
    co2_val  = last_row[7] if len(last_row) > 7 else "0"

    # Graph එක සඳහා අවසන් දත්ත 15 වෙන්කර ගැනීම
    chart_rows = valid_rows[-15:]
    times_list = [r[0].split(" ")[-1] for r in chart_rows]
    pm25_list  = [float(r[3]) if len(r) > 3 and r[3] else 0 for r in chart_rows]
    temp_list  = [float(r[6]) if len(r) > 6 and r[6] else 0 for r in chart_rows]
    co2_list   = [float(r[7]) if len(r) > 7 and r[7] else 0 for r in chart_rows]

    html_page = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta http-equiv="refresh" content="5">
        <title>MineNode Dashboard</title>
        <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
        <style>
            body {{
                margin: 0;
                padding: 0;
                background: #f4f9f6; 
                color: #2d3748;
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                display: flex;
                height: 100vh;
                overflow: hidden;
            }}
            .sidebar {{
                width: 250px;
                background-color: #ffffff;
                padding: 20px 0;
                display: flex;
                flex-direction: column;
                box-shadow: 2px 0 10px rgba(0,0,0,0.05);
                border-right: 1px solid #e2e8f0;
            }}
            .sidebar h2 {{
                text-align: center;
                color: #276749;
                margin-bottom: 30px;
            }}
            .menu-item {{
                padding: 15px 25px;
                color: #4a5568;
                font-size: 16px;
                cursor: pointer;
                transition: 0.3s;
                border-left: 4px solid transparent;
            }}
            .menu-item.active {{
                background-color: #e6fffa;
                color: #234e52;
                border-left: 4px solid #38b2ac;
            }}
            .main-content {{
                flex: 1;
                padding: 30px 40px;
                overflow-y: auto;
            }}
            .header {{
                display: flex;
                justify-content: space-between;
                align-items: center;
                margin-bottom: 30px;
                border-bottom: 1px solid #e2e8f0;
                padding-bottom: 15px;
            }}
            .header h1 {{
                margin: 0;
                font-size: 24px;
                color: #2d3748;
            }}
            .grid {{
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
                gap: 20px;
            }}
            .card {{
                background-color: #ffffff;
                border-radius: 12px;
                padding: 20px;
                box-shadow: 0 2px 5px rgba(0,0,0,0.05);
                border: 1px solid #edf2f7;
            }}
            .card.warning {{ border-left: 4px solid #e53935; }}
            .card.alert {{ border-left: 4px solid #fbc02d; }}
            .card.co2-card {{ border-left: 4px solid #3182ce; }}
            
            .card-title {{
                font-size: 14px;
                color: #718096;
                margin-bottom: 5px;
                font-weight: bold;
            }}
            .card-value {{
                font-size: 28px;
                font-weight: bold;
                color: #2d3748;
                margin: 10px 0;
            }}
            
            /* Stats Buttons/Badges Styling */
            .stats-container {{
                display: flex;
                gap: 6px;
                margin-top: 10px;
            }}
            .stat-btn {{
                background-color: #edf2f7;
                color: #4a5568;
                font-size: 11px;
                padding: 4px 6px;
                border-radius: 6px;
                font-weight: 600;
                border: 1px solid #e2e8f0;
            }}
            
            .chart-container {{
                margin-top: 30px;
                background: #ffffff;
                padding: 20px;
                border-radius: 12px;
                box-shadow: 0 2px 5px rgba(0,0,0,0.05);
                border: 1px solid #edf2f7;
            }}
        </style>
    </head>
    <body>
        <div class="sidebar">
            <h2>MineNode</h2>
            <div class="menu-item active">Dashboard</div>
            <div class="menu-item">Sensor Data Log</div>
            <div class="menu-item">System Alerts</div>
        </div>
        
        <div class="main-content">
            <div class="header">
                <h1>MineNode Environmental Monitoring System</h1>
                <div style="color: #718096; font-size: 14px;">Last Updated: <b>{time_val}</b> | Seq: <b>{seq_val}</b></div>
            </div>

            <div class="grid">
                <div class="card">
                    <div class="card-title">Temperature</div>
                    <div class="card-value">{temp_val} &deg;C</div>
                    <div class="stats-container">
                        <span class="stat-btn">Min: {t_min:.1f}</span>
                        <span class="stat-btn">Avg: {t_avg:.1f}</span>
                        <span class="stat-btn">Max: {t_max:.1f}</span>
                    </div>
                </div>

                <div class="card co2-card">
                    <div class="card-title">CO2 Level</div>
                    <div class="card-value">{co2_val} ppm</div>
                    <div class="stats-container">
                        <span class="stat-btn">Min: {co2_min:.0f}</span>
                        <span class="stat-btn">Avg: {co2_avg:.0f}</span>
                        <span class="stat-btn">Max: {co2_max:.0f}</span>
                    </div>
                </div>
                
                <div class="card alert">
                    <div class="card-title">Dust (PM 2.5)</div>
                    <div class="card-value">{pm25_val} &micro;g/m&sup3;</div>
                    <div class="stats-container">
                        <span class="stat-btn">Min: {p25_min:.1f}</span>
                        <span class="stat-btn">Avg: {p25_avg:.1f}</span>
                        <span class="stat-btn">Max: {p25_max:.1f}</span>
                    </div>
                </div>
                
                <div class="card">
                    <div class="card-title">Dust (PM 1.0)</div>
                    <div class="card-value">{pm1_val} &micro;g/m&sup3;</div>
                    <div class="stats-container">
                        <span class="stat-btn">Min: {p1_min:.1f}</span>
                        <span class="stat-btn">Avg: {p1_avg:.1f}</span>
                        <span class="stat-btn">Max: {p1_max:.1f}</span>
                    </div>
                </div>
                
                <div class="card warning">
                    <div class="card-title">Dust (PM 10)</div>
                    <div class="card-value">{pm10_val} &micro;g/m&sup3;</div>
                    <div class="stats-container">
                        <span class="stat-btn">Min: {p10_min:.1f}</span>
                        <span class="stat-btn">Avg: {p10_avg:.1f}</span>
                        <span class="stat-btn">Max: {p10_max:.1f}</span>
                    </div>
                </div>
            </div>

            <!-- Graph Container -->
            <div class="chart-container">
                <canvas id="historyChart" height="70"></canvas>
            </div>
        </div>

        <script>
            const ctx = document.getElementById('historyChart').getContext('2d');
            new Chart(ctx, {{
                type: 'line',
                data: {{
                    labels: {times_list},
                    datasets: [
                        {{
                            label: 'PM 2.5 Level (µg/m³)',
                            data: {pm25_list},
                            borderColor: '#38b2ac',
                            backgroundColor: 'rgba(56, 178, 172, 0.1)',
                            borderWidth: 2,
                            fill: true,
                            tension: 0.3
                        }},
                        {{
                            label: 'Temperature (°C)',
                            data: {temp_list},
                            borderColor: '#ed8936',
                            backgroundColor: 'rgba(237, 137, 54, 0.1)',
                            borderWidth: 2,
                            fill: true,
                            tension: 0.3
                        }},
                        {{
                            label: 'CO2 Level (ppm)',
                            data: {co2_list},
                            borderColor: '#3182ce',
                            backgroundColor: 'rgba(49, 130, 206, 0.1)',
                            borderWidth: 2,
                            fill: true,
                            tension: 0.3
                        }}
                    ]
                }},
                options: {{
                    responsive: true,
                    animation: false,
                    scales: {{
                        x: {{
                            title: {{
                                display: true,
                                text: 'Time (HH:MM:SS)',
                                font: {{ size: 13, weight: 'bold' }},
                                color: '#4a5568'
                            }}
                        }},
                        y: {{
                            beginAtZero: false,
                            title: {{
                                display: true,
                                text: 'Sensor Values',
                                font: {{ size: 13, weight: 'bold' }},
                                color: '#4a5568'
                            }}
                        }}
                    }}
                }}
            }});
        </script>
    </body>
    </html>
    """
    
    return html_page

if __name__ == "__main__":
    app.run(debug=True)
