"""ColdGuard Live Dashboard — Simulator & MQTT Mode (100% Offline)."""

import argparse
import csv
import hashlib
import json
import random
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from flask import Flask, Response, jsonify

app = Flask(__name__)
LOCK = threading.Lock()
DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)

STATE = {
    "readings": [],
    "rule_log": [],
    "led": "green",
    "lid_open": False,
    "temp": 5.0,
    "humidity": 46.0,
    "light": 2.0,
    "interval_sec": 2,
    "chain": [],
    "pending_block": [],
    "rule_timers": {"warm": None, "freeze": None, "lid": None},
    "rule_active": {"warm": False, "freeze": False, "lid": False},
}


def sha256_obj(obj) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def seal_block_if_ready():
    if len(STATE["pending_block"]) < 5:
        return
    prev_hash = STATE["chain"][-1]["block_hash"] if STATE["chain"] else "0" * 64
    readings_batch = list(STATE["pending_block"])
    STATE["pending_block"].clear()
    header = {
        "index": len(STATE["chain"]),
        "prev_hash": prev_hash,
        "readings_hash": sha256_obj(readings_batch),
    }
    block_hash = sha256_obj(header)
    STATE["chain"].append({**header, "readings": readings_batch, "block_hash": block_hash})


def verify_chain():
    expected_prev = "0" * 64
    for b in STATE["chain"]:
        if b["prev_hash"] != expected_prev:
            return False, f"Broken prev_hash link at Block {b['index']}"
        if sha256_obj(b["readings"]) != b["readings_hash"]:
            return False, f"Tampered reading inside Block {b['index']}"
        header = {
            "index": b["index"],
            "prev_hash": b["prev_hash"],
            "readings_hash": b["readings_hash"],
        }
        if sha256_obj(header) != b["block_hash"]:
            return False, f"Header hash mismatch at Block {b['index']}"
        expected_prev = b["block_hash"]
    return True, f"Intact ({len(STATE['chain'])} sealed blocks)"


def evaluate_rules(temp: float, light: float, now: float):
    # Hold times shortened to 6-10s so experiments are easy to demo live
    checks = [
        ("warm", temp > 8.0, 10, "red", f"Warm Excursion ({temp:.1f} C > 8.0 C)"),
        ("freeze", temp < 2.0, 10, "blue", f"Freeze Risk ({temp:.1f} C < 2.0 C)"),
        ("lid", light > 50.0, 6, "yellow", f"Lid Left Open ({light:.0f} lux > 50 lux)"),
    ]
    active_led = "green"
    ts = datetime.now().strftime("%H:%M:%S")
    for key, breached, hold, color, label in checks:
        if breached:
            if STATE["rule_timers"][key] is None:
                STATE["rule_timers"][key] = now
            elif not STATE["rule_active"][key] and (now - STATE["rule_timers"][key]) >= hold:
                STATE["rule_active"][key] = True
                STATE["rule_log"].insert(0, f"[{ts}] FIRED: {label} -> LED {color.upper()}")
        else:
            STATE["rule_timers"][key] = None
            if STATE["rule_active"][key]:
                STATE["rule_active"][key] = False
                STATE["rule_log"].insert(0, f"[{ts}] CLEARED: {key.upper()} back to normal")
        if STATE["rule_active"][key]:
            active_led = color
    STATE["led"] = active_led
    STATE["rule_log"] = STATE["rule_log"][:15]


def record_reading(temp: float, humidity: float, light: float, event: str = ""):
    row = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "temperature_c": round(temp, 2),
        "humidity_pct": round(humidity, 1),
        "light_lux": round(light, 1),
        "event": event,
    }
    STATE["readings"].append(row)
    STATE["readings"] = STATE["readings"][-120:]
    STATE["pending_block"].append(dict(row))
    seal_block_if_ready()
    evaluate_rules(temp, light, time.time())


def simulator_loop():
    while True:
        with LOCK:
            if STATE["lid_open"]:
                # Light & humidity react fast; temperature rises slowly (thermal inertia)
                STATE["light"] = 315.0 + random.uniform(-12, 12)
                STATE["humidity"] = min(82.0, STATE["humidity"] + 4.5 + random.uniform(-0.5, 0.5))
                STATE["temp"] = min(14.0, STATE["temp"] + 0.55 + random.uniform(-0.05, 0.1))
            else:
                STATE["light"] = max(0.0, 2.0 + random.uniform(-1, 1))
                STATE["humidity"] += (46.0 - STATE["humidity"]) * 0.25
                STATE["temp"] += (5.0 - STATE["temp"]) * 0.18
            record_reading(STATE["temp"], STATE["humidity"], STATE["light"])
            sleep_for = STATE["interval_sec"]
        time.sleep(sleep_for)


def start_mqtt_listener(broker: str, port: int, topic: str):
    import paho.mqtt.client as mqtt

    def on_message(client, userdata, msg):
        try:
            p = json.loads(msg.payload.decode("utf-8"))
        except json.JSONDecodeError:
            return
        with LOCK:
            t = float(p.get("temperature_c", p.get("temperature", STATE["temp"])))
            h = float(p.get("humidity_pct", p.get("humidity", STATE["humidity"])))
            l = float(p.get("light_lux", p.get("light", STATE["light"])))
            ev = str(p.get("event", ""))
            STATE["temp"], STATE["humidity"], STATE["light"] = t, h, l
            record_reading(t, h, l, event=ev)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_message = on_message
    client.connect(broker, port, keepalive=60)
    client.subscribe(topic)
    threading.Thread(target=client.loop_forever, daemon=True).start()


HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>ColdGuard Live Dashboard</title>
<style>
  body { font-family: system-ui, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 20px; }
  h1 { margin: 0 0 12px; font-size: 22px; display: flex; align-items: center; gap: 12px; }
  .led { width: 16px; height: 16px; border-radius: 50%; display: inline-block; box-shadow: 0 0 10px currentColor; }
  .grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 16px; }
  .card { background: #1e293b; border-radius: 10px; padding: 14px; }
  .label { font-size: 12px; color: #94a3b8; text-transform: uppercase; }
  .val { font-size: 28px; font-weight: 700; margin-top: 4px; }
  .controls { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }
  button { background: #334155; color: #f8fafc; border: none; padding: 10px 14px; border-radius: 8px; cursor: pointer; font-weight: 600; }
  button:hover { background: #475569; }
  .btn-warn { background: #d97706; } .btn-danger { background: #dc2626; } .btn-ok { background: #059669; }
  canvas { width: 100%; height: 260px; background: #0b1220; border-radius: 10px; display: block; }
  .split { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 16px; }
  pre { background: #0b1220; padding: 12px; border-radius: 8px; font-size: 12px; overflow-x: auto; max-height: 170px; }
  .ok { color: #34d399; } .bad { color: #f87171; }
</style>
</head>
<body>
  <h1><span id="led" class="led"></span> ColdGuard — Live Cold-Chain Dashboard</h1>
  <div class="grid">
    <div class="card"><div class="label">Temperature (2-8 C)</div><div class="val" id="temp">--</div></div>
    <div class="card"><div class="label">Humidity (% RH)</div><div class="val" id="hum">--</div></div>
    <div class="card"><div class="label">Light (lux)</div><div class="val" id="light">--</div></div>
    <div class="card"><div class="label">Sparrow LED / Mode</div><div class="val" id="ledText">GREEN</div></div>
  </div>
  <div class="controls">
    <button id="lidBtn" class="btn-warn" onclick="act('toggle_lid')">Open Container Lid (Simulate Breach)</button>
    <button onclick="act('mark_button')">Press Button (Blue Marker)</button>
    <button class="btn-danger" onclick="act('drop_shock')">Simulate Drop / Shock Event</button>
    <button onclick="act('toggle_interval')" id="intBtn">Interval: 2s (Switch to 10s Low-Power)</button>
    <button class="btn-danger" onclick="act('tamper_block')">Tamper Block 0 (Test Hash Chain)</button>
    <button class="btn-ok" onclick="window.location='/api/export_csv'">Export CSV</button>
  </div>
  <canvas id="chart" width="900" height="260"></canvas>
  <div class="split">
    <div class="card">
      <div class="label">Rule Log (IF - FOR - THEN)</div>
      <pre id="ruleLog">Waiting for events...</pre>
    </div>
    <div class="card">
      <div class="label">SHA-256 Hash Chain Integrity</div>
      <div id="chainStatus" style="margin: 8px 0; font-weight: 700;">--</div>
      <pre id="chainHash">Blocks seal automatically every 5 readings...</pre>
    </div>
  </div>
<script>
async function act(cmd) { await fetch('/api/action/' + cmd, {method: 'POST'}); refresh(); }
function drawChart(readings) {
  const c = document.getElementById('chart'), ctx = c.getContext('2d');
  ctx.clearRect(0, 0, c.width, c.height);
  if (readings.length < 2) return;
  const pad = 35, w = c.width - pad * 2, h = c.height - pad * 2;
  // 2C - 8C safe band
  const y8 = pad + h * (1 - 8 / 20), y2 = pad + h * (1 - 2 / 20);
  ctx.fillStyle = 'rgba(16, 185, 129, 0.12)';
  ctx.fillRect(pad, y8, w, y2 - y8);
  const series = [
    {key: 'temperature_c', max: 20, color: '#ef4444', label: 'Temp (0-20 C)'},
    {key: 'humidity_pct', max: 100, color: '#38bdf8', label: 'Humidity (0-100%)'},
    {key: 'light_lux', max: 400, color: '#facc15', label: 'Light (0-400 lux)'}
  ];
  readings.forEach((r, i) => {
    if (!r.event) return;
    const x = pad + (i / (readings.length - 1)) * w;
    ctx.strokeStyle = r.event === 'button' ? '#3b82f6' : (r.event === 'fall' ? '#f97316' : '#facc15');
    ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.moveTo(x, pad); ctx.lineTo(x, pad + h); ctx.stroke(); ctx.setLineDash([]);
  });
  series.forEach((s, idx) => {
    ctx.strokeStyle = s.color; ctx.lineWidth = 2; ctx.beginPath();
    readings.forEach((r, i) => {
      const x = pad + (i / (readings.length - 1)) * w;
      const y = pad + h * (1 - Math.min(s.max, Math.max(0, r[s.key])) / s.max);
      i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    });
    ctx.stroke();
    ctx.fillStyle = s.color; ctx.font = '12px sans-serif'; ctx.fillText(s.label, pad + idx * 145, 20);
  });
}
async function refresh() {
  const res = await fetch('/api/state'); const d = await res.json();
  document.getElementById('temp').textContent = d.temp.toFixed(1) + ' C';
  document.getElementById('hum').textContent = d.humidity.toFixed(1) + ' %';
  document.getElementById('light').textContent = d.light.toFixed(0) + ' lux';
  const colors = {green: '#22c55e', yellow: '#eab308', red: '#ef4444', blue: '#3b82f6'};
  const led = document.getElementById('led');
  led.style.background = colors[d.led]; led.style.color = colors[d.led];
  document.getElementById('ledText').textContent = d.led.toUpperCase();
  document.getElementById('lidBtn').textContent = d.lid_open ? 'Close Container Lid' : 'Open Container Lid (Simulate Breach)';
  document.getElementById('intBtn').textContent = 'Interval: ' + d.interval_sec + 's (Toggle Low-Power)';
  document.getElementById('ruleLog').textContent = d.rule_log.length ? d.rule_log.join('\\n') : 'No alerts yet.';
  const cs = document.getElementById('chainStatus');
  cs.textContent = (d.chain_valid ? 'VERIFIED: ' : 'ALERT: ') + d.chain_msg;
  cs.className = d.chain_valid ? 'ok' : 'bad';
  document.getElementById('chainHash').textContent = 'Latest Anchor Hash:\\n' + d.latest_hash;
  drawChart(d.readings);
}
setInterval(refresh, 1500); refresh();
</script>
</body>
</html>"""


@app.route("/")
def index():
    return HTML_PAGE


@app.route("/api/state")
def api_state():
    with LOCK:
        valid, msg = verify_chain()
        latest_hash = STATE["chain"][-1]["block_hash"] if STATE["chain"] else "(waiting for 5 readings)"
        return jsonify({
            "temp": STATE["temp"],
            "humidity": STATE["humidity"],
            "light": STATE["light"],
            "led": STATE["led"],
            "lid_open": STATE["lid_open"],
            "interval_sec": STATE["interval_sec"],
            "readings": STATE["readings"][-60:],
            "rule_log": STATE["rule_log"],
            "chain_valid": valid,
            "chain_msg": msg,
            "latest_hash": latest_hash,
        })


@app.route("/api/action/<cmd>", methods=["POST"])
def api_action(cmd):
    with LOCK:
        ts = datetime.now().strftime("%H:%M:%S")
        if cmd == "toggle_lid":
            STATE["lid_open"] = not STATE["lid_open"]
            ev = "light_change" if STATE["lid_open"] else ""
            if STATE["lid_open"]:
                STATE["light"] = 320.0
                STATE["rule_log"].insert(0, f"[{ts}] INSTANT EVENT: light_change (320 lux)")
            record_reading(STATE["temp"], STATE["humidity"], STATE["light"], event=ev)
        elif cmd == "mark_button":
            STATE["rule_log"].insert(0, f"[{ts}] BUTTON MARKER pressed")
            record_reading(STATE["temp"], STATE["humidity"], STATE["light"], event="button")
        elif cmd == "drop_shock":
            STATE["rule_log"].insert(0, f"[{ts}] INSTANT EVENT: fall / shock detected (<1s)")
            record_reading(STATE["temp"], STATE["humidity"], STATE["light"], event="fall")
        elif cmd == "toggle_interval":
            STATE["interval_sec"] = 10 if STATE["interval_sec"] == 2 else 2
        elif cmd == "tamper_block" and STATE["chain"]:
            STATE["chain"][0]["readings"][0]["temperature_c"] = 5.01
            STATE["rule_log"].insert(0, f"[{ts}] ATTACK: Edited Block 0 temperature_c to 5.01")
    return jsonify({"ok": True})


@app.route("/api/export_csv")
def export_csv():
    csv_path = DATA_DIR / "sparrow_export.csv"
    with LOCK:
        rows = list(STATE["readings"])
    fieldnames = ["timestamp", "temperature_c", "humidity_pct", "light_lux", "event"]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return Response(
        csv_path.read_text(encoding="utf-8"),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=sparrow_export.csv"},
    )


def main():
    parser = argparse.ArgumentParser(description="ColdGuard Live Dashboard")
    parser.add_argument("--mqtt", action="store_true", help="Subscribe to live Sparrow MQTT broker")
    parser.add_argument("--broker", default="192.168.4.1", help="MQTT broker IP on SparrowLab WiFi")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--topic", default="sparrow/+/telemetry")
    args = parser.parse_args()

    if args.mqtt:
        print(f"Connecting to MQTT broker {args.broker}:{args.port} ({args.topic})...")
        start_mqtt_listener(args.broker, args.port, args.topic)
    else:
        print("Starting in local Simulator Mode...")
        threading.Thread(target=simulator_loop, daemon=True).start()

    print("Open http://127.0.0.1:5000 in your browser.")
    app.run(host="127.0.0.1", port=5000, debug=False)


if __name__ == "__main__":
    main()