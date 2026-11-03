from flask import Flask
import csv
import os

app = Flask(__name__)

@app.route("/")
def home():
    csv_file_path = "sensor_log.csv"
    
    # Error screen styled in green theme
    error_style = "background: radial-gradient(circle, #25523b, #12281c); color: white; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; text-align: center; padding-top: 20%;"
    if not os.path.exists(csv_file_path):
        return f"<body style='{error_style}'><h1>No data found! Please start the UDP Receiver.</h1></body>"
    
    last_row = None
    with open(csv_file_path, "r") as file:
        reader = csv.reader(file)
        for row in reader:
            if row: 
                last_row = row
                
    if not last_row or last_row[0] == "time":
        return f"<body style='{error_style}'><h1>Waiting for sensor data...</h1></body>"

    time_val = last_row[0]
    seq_val = last_row[1]
    pm1_val = last_row[2]
    pm25_val = last_row[3]
    pm4_val = last_row[4]
    pm10_val = last_row[5]
    temp_val = last_row[6]

    html_page = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta http-equiv="refresh" content="5">
        <title>MineNode Dashboard</title>
        <style>
            body {{
                margin: 0;
                padding: 0;
                background: linear-gradient(135deg, #1b3d2b, #12281c); /* Dark green background */
                color: #ffffff;
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                display: flex;
                height: 100vh;
                overflow: hidden;
            }}
            /* Sidebar Styling */
            .sidebar {{
                width: 250px;
                background-color: #173223;
                padding: 20px 0;
                display: flex;
                flex-direction: column;
                box-shadow: 2px 0 10px rgba(0,0,0,0.5);
            }}
            .sidebar h2 {{
                text-align: center;
                color: #e0f2e9;
                margin-bottom: 30px;
                font-weight: 600;
                letter-spacing: 1px;
            }}
            .menu-item {{
                padding: 15px 25px;
                color: #a0c2b1;
                font-size: 16px;
                cursor: pointer;
                transition: 0.3s;
                border-left: 4px solid transparent;
            }}
            .menu-item.active {{
                background-color: #244f37;
                color: #ffffff;
                border-left: 4px solid #4CAF50;
            }}
            /* Main Content Styling */
            .main-content {{
                flex: 1;
                padding: 30px 40px;
                overflow-y: auto;
            }}
            .header {{
                display: flex;
                justify-content: space-between;
                align-items: center;
                margin-bottom: 40px;
                border-bottom: 1px solid #244f37;
                padding-bottom: 15px;
            }}
            .header h1 {{
                margin: 0;
                font-size: 24px;
                font-weight: 400;
            }}
            .user-profile {{
                font-size: 16px;
                color: #a0c2b1;
            }}
            /* Grid and Cards */
            .grid {{
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
                gap: 20px;
            }}
            .card {{
                background-color: #244f37; /* Lighter green card */
                border-radius: 12px;
                padding: 25px;
                box-shadow: 0 4px 6px rgba(0,0,0,0.3);
                position: relative;
                overflow: hidden;
            }}
            .card.warning {{
                background: linear-gradient(135deg, #e53935, #c62828); /* Red warning card */
            }}
            .card.alert {{
                background: linear-gradient(135deg, #fbc02d, #f57f17); /* Yellow alert card */
                color: #121212;
            }}
            .card-title {{
                font-size: 14px;
                opacity: 0.8;
                margin-bottom: 10px;
            }}
            .card-value {{
                font-size: 32px;
                font-weight: bold;
                margin: 0;
            }}
            .card-subtitle {{
                font-size: 12px;
                opacity: 0.7;
                margin-top: 5px;
            }}
            .meta-info {{
                margin-top: 40px;
                font-size: 14px;
                color: #a0c2b1;
            }}
        </style>
    </head>
    <body>

        <!-- Sidebar -->
        <div class="sidebar">
            <h2>MineNode</h2>
            <div class="menu-item active">Dashboard</div>
            <div class="menu-item">Sensor Data Log</div>
            <div class="menu-item">Export CSV</div>
            <div class="menu-item">System Alerts</div>
            <div class="menu-item">Settings</div>
        </div>

        <!-- Main Content -->
        <div class="main-content">
            <div class="header">
                <h1>MineNode Environmental Monitoring System</h1>
                <div class="user-profile">Status: Online | Node: STM32 Base</div>
            </div>

            <div class="grid">
                <!-- Temperature Card -->
                <div class="card">
                    <div class="card-title">Temperature</div>
                    <div class="card-value">{temp_val} &deg;C</div>
                    <div class="card-subtitle">Ambient Environment</div>
                </div>

                <!-- PM 2.5 Card (Highlighted based on standard air quality) -->
                <div class="card alert">
                    <div class="card-title">Dust Level (PM 2.5)</div>
                    <div class="card-value">{pm25_val} &micro;g/m&sup3;</div>
                    <div class="card-subtitle">Critical Particulate Matter</div>
                </div>

                <!-- PM 1.0 Card -->
                <div class="card">
                    <div class="card-title">Dust Level (PM 1.0)</div>
                    <div class="card-value">{pm1_val} &micro;g/m&sup3;</div>
                    <div class="card-subtitle">Ultrafine Particles</div>
                </div>

                <!-- PM 4.0 Card -->
                <div class="card">
                    <div class="card-title">Dust Level (PM 4.0)</div>
                    <div class="card-value">{pm4_val} &micro;g/m&sup3;</div>
                    <div class="card-subtitle">Respirable Dust</div>
                </div>

                <!-- PM 10 Card -->
                <div class="card warning">
                    <div class="card-title">Dust Level (PM 10)</div>
                    <div class="card-value">{pm10_val} &micro;g/m&sup3;</div>
                    <div class="card-subtitle">Coarse Dust Warning</div>
                </div>
            </div>

            <div class="meta-info">
                Last Updated: <b>{time_val}</b> | Data Packet Sequence: <b>{seq_val}</b>
            </div>
        </div>

    </body>
    </html>
    """
    
    return html_page

if __name__ == "__main__":
    app.run(debug=True)