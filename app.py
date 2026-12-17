"""Smart Agriculture local dashboard. Requires existing demo_data.csv."""
import csv
import os
import math
from pathlib import Path

import requests
from flask import Flask, jsonify, render_template_string, request
from sklearn.tree import DecisionTreeClassifier

app = Flask(__name__)
ESP_URL = os.getenv("ESP_URL", "http://192.168.4.1").rstrip("/")
CONTROL_KEY = os.getenv("CONTROL_KEY", "")
with Path(__file__).with_name("demo_data.csv").open(newline="", encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))
# Separate models trained on the same original demo dataset, never impute
# a made-up soil reading. Select a model using only available inputs.
feature_sets = {
    "full": ["moisture", "temperature", "humidity", "red_ratio", "green_ratio"],
    "climate_colour": ["temperature", "humidity", "red_ratio", "green_ratio"],
    "soil_climate": ["moisture", "temperature", "humidity"],
    "climate": ["temperature", "humidity"],
}
models = {}
for name, features in feature_sets.items():
    model = DecisionTreeClassifier(max_depth=5, random_state=42)
    model.fit([[float(row[k]) for k in features] for row in rows],
              [row["crop"] for row in rows])
    models[name] = model
print(f"Trained {len(models)} demo models using {len(rows)} dataset rows.")

def number(value):
    try:
        v = float(value)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None

@app.get("/api")
def api():
    try:
        response = requests.get(ESP_URL + "/data", timeout=3)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or "valid" not in data:
            return jsonify(error="Waiting for ESP32 sensor readings"), 503
        rgb = [number(data.get(k)) for k in ("red_hz", "green_hz", "blue_hz")]
        soil = number(data.get("moisture")) if data.get("valid") is True else None
        temp, hum = (number(data.get(k)) for k in ("temperature", "humidity"))
        colour_valid = all(v is not None and v > 0 for v in rgb)
        data["colour_valid"] = colour_valid
        soil_valid = soil is not None and 0 <= soil <= 100
        climate_valid = temp is not None and hum is not None and 0 <= hum <= 100
        data["experimental_crop"] = "Insufficient sensor data"
        data["prediction_model"] = None
        data["prediction_inputs"] = []
        if climate_valid:
            key = ("full" if colour_valid else "soil_climate") if soil_valid else ("climate_colour" if colour_valid else "climate")
            values = {"moisture": soil, "temperature": temp, "humidity": hum}
            if colour_valid:
                total = sum(rgb)
                values.update(red_ratio=rgb[0]/total, green_ratio=rgb[1]/total)
            fields = feature_sets[key]
            data["experimental_crop"] = str(models[key].predict([[values[k] for k in fields]])[0])
            data["prediction_model"] = key
            data["prediction_inputs"] = fields
        return jsonify(data)
    except (requests.RequestException, ValueError, TypeError):
        return jsonify(error="Cannot read ESP32. Check Wi-Fi, ESP_URL and /data."), 503

@app.post("/control")
def control():
    # This Flask server is local-only. Reject cross-origin browser commands.
    origin = request.headers.get("Origin")
    if origin and origin.rstrip("/") != request.host_url.rstrip("/"):
        return jsonify(message="Cross-origin control blocked"), 403
    if not request.is_json:
        return jsonify(message="JSON command required"), 415
    payload = request.get_json(silent=True)
    command = payload.get("mode") if isinstance(payload, dict) else None
    if command not in ("auto", "manual", "on", "off"):
        return jsonify(message="Invalid command"), 400
    if not CONTROL_KEY:
        return jsonify(message="Set CONTROL_KEY in PowerShell before starting app.py"), 403
    try:
        r = requests.post(ESP_URL + "/control", params={"mode": command},
                          headers={"X-Control-Key": CONTROL_KEY}, timeout=5)
        return jsonify(message=r.text), r.status_code
    except requests.RequestException:
        return jsonify(message="ESP32 not reachable; check connection"), 503

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Smart Agriculture | Farm Monitor</title>
<style>
:root{--bg:#f3f6f0;--paper:#fff;--ink:#162e25;--muted:#637568;--line:#e1e7df;--green:#23744c;--dark:#173d2e;--amber:#a16207;--red:#b42318}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 'Segoe UI',Arial,sans-serif}button,select{font:inherit}button{cursor:pointer}button:disabled{cursor:not-allowed;opacity:.5}.danger{background:#a72c24;color:white;border-color:#a72c24}.danger:hover{background:#86221c}.control-row{display:flex;gap:9px;flex-wrap:wrap}.control-row button[aria-pressed="true"]{outline:2px solid #23744c;outline-offset:2px;background:#e3f2e7;color:#175635}.control-status{color:var(--muted);font-size:13px;margin:10px 0 0}.control-meta{display:flex;gap:15px;flex-wrap:wrap;margin:12px 0;color:var(--muted);font-size:12px}.control-panel{margin-bottom:18px}a{color:inherit;text-decoration:none}aside{position:fixed;inset:0 auto 0 0;width:228px;background:var(--dark);color:#f3f8ef;padding:28px 19px;display:flex;flex-direction:column;z-index:5}.brand{display:flex;gap:11px;align-items:center;margin:0 0 38px;font-size:18px;font-weight:700;line-height:1.2}.brand span{font-size:11px;color:#b8d2bd;font-weight:400}.logo{width:42px;height:42px;border-radius:13px;background:#d8ebbe;color:#173d2e;display:grid;place-items:center;font-size:24px}.nav{display:grid;gap:8px}.nav a{padding:11px 13px;border-radius:8px;color:#d4e2d7}.nav a:hover,.nav a:first-child{background:#285640;color:white}.sidebottom{margin-top:auto;border-top:1px solid #42634f;padding-top:16px;color:#c1d8c6;font-size:12px}.sidebottom a{display:block;margin-top:12px;color:white;text-decoration:underline}
main{margin-left:228px;padding:30px 35px 35px;max-width:1700px}.top{display:flex;justify-content:space-between;align-items:center;gap:15px;margin-bottom:24px}h1{margin:0;font-size:30px;letter-spacing:-.9px;line-height:1.15}h2{font-size:17px;margin:0}h3{margin:0;font-size:15px}.sub{color:var(--muted);margin:6px 0 0}.actions{display:flex;gap:9px;align-items:center;flex-wrap:wrap}.btn,select{border:1px solid #d5ded5;background:white;color:var(--ink);border-radius:8px;padding:9px 12px;font-weight:600}.btn:hover{background:#e6f0e5}.primary{background:var(--green);color:white;border-color:var(--green)}.primary:hover{background:#175635}.status{display:inline-flex;align-items:center;gap:7px;padding:6px 10px;border-radius:20px;background:#e8eee9;color:#52655a;font-weight:600;font-size:12px;white-space:nowrap}.dot{height:8px;width:8px;background:currentColor;border-radius:50%}.online{color:#176b43;background:#e5f5e9}.offline{color:#a13727;background:#ffebe5}.hero{background:linear-gradient(115deg,#1d4935,#326a4c);color:white;border-radius:16px;padding:25px 27px;display:flex;justify-content:space-between;align-items:center;gap:20px;margin-bottom:22px}.hero h2{font-size:25px;letter-spacing:-.6px}.hero p{color:#d6e7d7;margin:5px 0 0}.hero .hero-stat{border-left:1px solid #ffffff38;padding-left:24px;min-width:165px}.hero-stat strong{font-size:25px;display:block}.hero-stat small{color:#d6e7d7}
.cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:15px;margin-bottom:20px}.card,.panel{background:var(--paper);border:1px solid var(--line);border-radius:13px;padding:19px;min-width:0}.metric-head{display:flex;align-items:center;justify-content:space-between;color:var(--muted);font-weight:600;gap:6px}.symbol{background:#e8f1e7;color:var(--green);border-radius:10px;padding:7px;display:grid;place-items:center;width:35px;height:35px}.symbol svg{width:21px;height:21px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}.metric-value{font-size:32px;font-weight:700;letter-spacing:-1px;line-height:1.15;margin:15px 0 8px;font-variant-numeric:tabular-nums}.metric-note{color:var(--muted);font-size:12px}.track{height:6px;border-radius:5px;background:#edf1eb;overflow:hidden;margin:11px 0 6px}.track i{display:block;height:100%;width:0;background:#3b9d6a;border-radius:5px;transition:width .35s}.grid{display:grid;grid-template-columns:minmax(0,1.7fr) minmax(0,1fr);gap:17px;margin-bottom:18px}.sectionhead{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:16px}.sectionhead .sub{font-size:12px}.legend{display:flex;gap:13px;flex-wrap:wrap;color:var(--muted);font-size:12px}.legend span:before{content:"";display:inline-block;width:9px;height:9px;border-radius:3px;background:var(--c);margin-right:6px}.chart{width:100%;height:250px;display:block}.chart-note{font-size:11px;color:var(--muted);margin:6px 0 0}.rgb-line{display:grid;grid-template-columns:48px 1fr 68px;align-items:center;gap:10px;margin:16px 0}.rgb-line b{text-align:right;font-size:12px;font-variant-numeric:tabular-nums}.rgb-line .track{margin:0;height:10px}.notice{border-radius:8px;padding:12px 13px;background:#fff5df;color:#81520c;font-size:12px;line-height:1.5}.notice.good{background:#e9f5e9;color:#25613d}.colour-status{margin:16px 0;color:var(--muted);font-size:13px}.crop-title{font-size:26px;font-weight:700;margin:10px 0;line-height:1.2}.crop-note{color:var(--muted);margin:10px 0}.facts{display:grid;grid-template-columns:1fr 1fr;gap:9px}.fact{padding:11px;border-radius:8px;background:#f4f7f2;min-width:0}.fact span{color:var(--muted);font-size:11px;display:block}.fact b{font-size:14px;overflow-wrap:anywhere}.footer{display:flex;justify-content:space-between;flex-wrap:wrap;gap:10px;color:var(--muted);font-size:12px}.stale{opacity:.55}section{scroll-margin-top:20px}.alert{margin:0 0 18px;padding:12px 15px;border-radius:8px;background:#ffebe5;color:#8d2c20;display:none}.alert.visible{display:block}
@media(max-width:1100px){aside{width:185px}main{margin-left:185px;padding:24px}.cards{grid-template-columns:repeat(2,1fr)}}@media(max-width:800px){aside{position:static;width:auto;padding:15px 18px;flex-direction:row;align-items:center;gap:15px;flex-wrap:wrap}.brand{margin:0}.nav{display:flex;gap:2px;overflow:auto}.nav a{font-size:12px;padding:7px}.sidebottom{display:none}main{margin:0;padding:18px}.grid{grid-template-columns:1fr}.top{align-items:flex-start;flex-direction:column}.hero{padding:20px}.hero h2{font-size:23px}}@media(max-width:450px){.cards{gap:10px}.card,.panel{padding:13px}.metric-value{font-size:25px}.hero{align-items:flex-start;flex-direction:column}.hero .hero-stat{border-left:0;padding-left:0}h1{font-size:26px}.metric-head{font-size:12px}.symbol{width:29px;height:29px}}
</style>
</head>
<body>
<aside>
<div class="brand"><div class="logo">🌱</div><div>Smart Agriculture<br><span>Farm monitoring system</span></div></div>
<nav class="nav"><a href="#overview">Overview</a><a href="#irrigation">Irrigation control</a><a href="#analytics">Live analytics</a><a href="#colour-sensor">Colour sensor</a><a href="#prediction">Crop prediction</a><a href="#device">Device diagnostics</a></nav>
<div class="sidebottom">ESP32 • Local monitoring<a href="{{ esp_url }}" target="_blank" rel="noopener">Open irrigation controls ↗</a></div>
</aside>
<main>
<header class="top" id="overview"><div><h1>Farm overview</h1><p class="sub">Live environmental and irrigation monitoring</p></div><div class="actions"><span class="status" id="connection"><i class="dot"></i> Connecting</span><button class="btn" id="refresh">Refresh</button><button class="btn primary" id="download">Export CSV</button></div></header>
<div id="alert" class="alert" role="alert"></div>
<div id="readings">
<section class="hero"><div><p>Current soil condition</p><h2 id="condition">Waiting for sensor data</h2><p id="heroNote">Monitoring soil and environmental readings.</p></div><div class="hero-stat"><small>IRRIGATION MODE</small><strong id="mode">—</strong><small id="pumpLabel">Pump status unavailable</small></div></section>
<section class="cards">
<div class="card"><div class="metric-head">Soil moisture<div class="symbol"><svg viewBox="0 0 24 24"><path d="M12 2C9 7 5 10 5 15a7 7 0 0 0 14 0c0-5-4-8-7-13Z"/><path d="M8 15a4 4 0 0 0 4 4"/></svg></div></div><div class="metric-value" id="moisture">—</div><div class="track"><i id="moistureBar"></i></div><div class="metric-note">Auto starts below 30%</div></div>
<div class="card"><div class="metric-head">Temperature<div class="symbol"><svg viewBox="0 0 24 24"><path d="M10 14V5a2 2 0 0 1 4 0v9a5 5 0 1 1-4 0Z"/><path d="M12 10v7"/></svg></div></div><div class="metric-value" id="temperature">—</div><div class="metric-note">Ambient air · DHT11</div></div>
<div class="card"><div class="metric-head">Humidity<div class="symbol"><svg viewBox="0 0 24 24"><path d="M4 18h16L23 13l-4-4-4 1-4-6-5 5H3l-2 4Z"/></svg></div></div><div class="metric-value" id="humidity">—</div><div class="track"><i id="humidityBar" style="background:#448eb8"></i></div><div class="metric-note">Relative air humidity</div></div>
<div class="card"><div class="metric-head">Water pump<div class="symbol"><svg viewBox="0 0 24 24"><path d="M3 8h14v5h-5v6H3zM17 10h4v4M7 8V4h7v4"/></svg></div></div><div class="metric-value" id="pump">—</div><div class="metric-note" id="pumpNote">Waiting for device</div></div>
</section>
<section class="panel control-panel" id="irrigation">
<div class="sectionhead"><div><h2>Irrigation control</h2><p class="sub">Select a mode or manually operate the pump</p></div><span class="status" id="controlMode">Waiting</span></div>
<div class="control-row"><button class="btn" id="autoBtn" aria-pressed="false" disabled>Automatic mode</button><button class="btn" id="manualBtn" aria-pressed="false" disabled>Manual mode</button><button class="btn primary" id="onBtn" disabled>Pump ON</button><button class="btn danger" id="offBtn" disabled>Pump OFF</button></div>
<div class="control-meta"><span>Current pump runtime: <b id="runtime">—</b></span></div>
<p class="control-status" id="controlFeedback" role="status">Auto runs while a valid dry indication is present. Manual ON stays active until OFF or switching to Auto. Manual overrides soil readings; supervise the pump.</p>
</section>
<div class="grid">
<section class="panel" id="analytics"><div class="sectionhead"><div><h2>Live sensor trends</h2><p class="sub">Moisture and humidity (%) · temperature (°C)</p></div><select id="range" aria-label="Chart time range"><option value="30">1 min</option><option value="150">5 min</option><option value="450">15 min</option></select></div><div class="legend"><span style="--c:#26865a">Moisture</span><span style="--c:#4389b0">Humidity</span><span style="--c:#de8e34">Temperature</span></div><canvas class="chart" id="chart"></canvas><p class="chart-note">Samples collected while this page is open; temperature uses the right axis.</p></section>
<section class="panel" id="colour-sensor"><div class="sectionhead"><div><h2>Colour sensor</h2><p class="sub">TCS3200 · relative frequencies</p></div><span class="status" id="rgbStatus">Waiting</span></div>
<div class="rgb-line"><span>Red</span><div class="track"><i id="rbar" style="background:#dc5c57"></i></div><b id="red">—</b></div>
<div class="rgb-line"><span>Green</span><div class="track"><i id="gbar"></i></div><b id="green">—</b></div>
<div class="rgb-line"><span>Blue</span><div class="track"><i id="bbar" style="background:#4d83c5"></i></div><b id="blue">—</b></div>
<div class="colour-status">Detected colour: <strong id="colour">—</strong></div><div class="notice" id="rgbNotice">Waiting for colour readings.</div></section>
</div>
<div class="grid">
<section class="panel" id="prediction"><div class="sectionhead"><div><h2>Crop recommendation</h2><p class="sub">Decision Tree · synthetic demo dataset</p></div><span class="status" id="modelState">Waiting</span></div><div class="crop-title" id="crop">Pending sensor data</div><p class="crop-note" id="cropNote">Requires valid moisture, temperature, humidity and colour readings.</p><div class="notice">Experimental expo model, not validated agricultural advice. No nutrient, pH or water-quality measurement is available.</div></section>
<section class="panel" id="device"><div class="sectionhead"><div><h2>Device diagnostics</h2><p class="sub">ESP32 sensor and connection status</p></div></div><div class="facts"><div class="fact"><span>Soil ADC</span><b id="raw">—</b></div><div class="fact"><span>Digital output</span><b id="digital">—</b></div><div class="fact"><span>Soil sensor</span><b id="valid">—</b></div><div class="fact"><span>Wi-Fi status</span><b id="wifi">—</b></div><div class="fact"><span>Device timestamp</span><b id="timestamp">—</b></div><div class="fact"><span>ESP32 source</span><b>{{ esp_url }}</b></div></div></section>
</div></div>
<footer class="footer"><span>Last successful update: <b id="lastUpdate">—</b></span><span>Local dashboard · Refresh every 2 seconds</span></footer>
</main>
<script>
const $=id=>document.getElementById(id);
const set=(id,value)=>{$(id).textContent=value};
const finite=v=>typeof v==='number'&&Number.isFinite(v);
const fmt=(v,unit='')=>finite(v)?v.toFixed(1)+unit:'Unavailable';
const width=(id,v)=>{$(id).style.width=Math.max(0,Math.min(100,finite(v)?v:0))+'%'};
let history=[], busy=false, commandBusy=false, latest=null, connected=false;
function controlButtons(){
 const d=latest||{}, ok=connected&&d.controller_ready===true&&!commandBusy;
 $('autoBtn').disabled=!ok; $('manualBtn').disabled=!ok; $('offBtn').disabled=!connected||commandBusy;
 $('onBtn').disabled=!ok||d.mode!=='Manual';
 $('autoBtn').setAttribute('aria-pressed',String(d.mode==='Auto'));
 $('manualBtn').setAttribute('aria-pressed',String(d.mode==='Manual'));
}
async function command(mode){
 if(commandBusy)return;
 commandBusy=true;controlButtons();set('controlFeedback','Sending command...');
 try{
  const r=await fetch('/control',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode})});
  const d=await r.json();set('controlFeedback',d.message||'Unknown response');
 }catch(e){set('controlFeedback','Command failed. Check network connection.')}
 finally{commandBusy=false;controlButtons();update()}
}
$('autoBtn').onclick=()=>command('auto');
$('manualBtn').onclick=()=>command('manual');
$('onBtn').onclick=()=>command('on');
$('offBtn').onclick=()=>command('off');
function badge(id,label,kind=''){$(id).className='status '+kind;set(id,label)}
function chart(){
 const c=$('chart'), dpr=window.devicePixelRatio||1, w=c.clientWidth,h=c.clientHeight;
 if(!w||!h)return;
 c.width=Math.round(w*dpr);c.height=Math.round(h*dpr);const ctx=c.getContext('2d');ctx.scale(dpr,dpr);
 const l=36,r=w-36,t=12,b=h-25, now=Date.now(), end=now, start=end-Number($('range').value)*2000;
 const samples=history.filter(s=>s.time>=start), temps=samples.map(s=>s.temperature).filter(finite);
 const tmin=Math.min(0,...temps),tmax=Math.max(50,...temps), y=(v,min,max)=>b-(v-min)/(max-min)*(b-t),x=ms=>l+(ms-start)/(end-start)*(r-l);
 ctx.font='11px Segoe UI, Arial';ctx.fillStyle='#637568';ctx.strokeStyle='#e4e9e3';ctx.lineWidth=1;
 for(let i=0;i<=4;i++){let v=i*25, yy=y(v,0,100);ctx.beginPath();ctx.moveTo(l,yy);ctx.lineTo(r,yy);ctx.stroke();ctx.textAlign='right';ctx.fillText(v+'%',l-5,yy+4);ctx.textAlign='left';ctx.fillText(Math.round(tmin+(tmax-tmin)*i/4)+'°',r+4,yy+4)}
 ctx.textAlign='left';ctx.fillText(new Date(start).toLocaleTimeString(),l,b+19);ctx.textAlign='right';ctx.fillText('Now',r,b+19);
 for(const [key,color,min,max] of [['moisture','#26865a',0,100],['humidity','#4389b0',0,100],['temperature','#de8e34',tmin,tmax]]){
  ctx.strokeStyle=color;ctx.fillStyle=color;ctx.lineWidth=2.4;ctx.beginPath();let active=false,previous=null;
  for(const s of samples){const v=s[key];if(!finite(v)){active=false;continue}const px=x(s.time),py=y(v,min,max);if(!active||s.time-previous>7000)ctx.moveTo(px,py);else ctx.lineTo(px,py);active=true;previous=s.time}ctx.stroke();
  const latest=[...samples].reverse().find(s=>finite(s[key]));if(latest){ctx.beginPath();ctx.arc(x(latest.time),y(latest[key],min,max),3,0,2*Math.PI);ctx.fill()}
 }
 if(!samples.length){ctx.fillStyle='#637568';ctx.textAlign='center';ctx.fillText('Waiting for live samples',(l+r)/2,(t+b)/2)}
}
function render(d){
 const valid=d.valid===true, pump=typeof d.pump==='boolean'?d.pump:null;
 latest=d;connected=true;controlButtons();
 badge('controlMode',d.mode||'Unknown',d.mode==='Auto'?'online':'');
 set('runtime',finite(d.pump_runtime_seconds)?d.pump_runtime_seconds+'s':'—');
 badge('connection','ESP32 connected','online');
 $('alert').classList.remove('visible');$('readings').classList.remove('stale');
 set('condition',d.condition||'Soil reading unavailable');
 set('heroNote',d.mode==='Manual'?(pump?'Manual pump running. Press OFF to stop.':'Manual mode: automatic watering disabled.'):valid?(pump?'Irrigation is active.':'Monitoring soil moisture and irrigation demand.'):d.soil_source==='Digital only'?'Using verified digital dry/wet threshold; moisture percentage unavailable.':'Auto blocked: soil reading unreliable. Check AO wiring and calibration.');
 set('mode',d.mode||'Unknown');set('pumpLabel',pump===null?'Pump status unavailable':pump?'Pump active':'Pump stopped');
 set('moisture',valid?fmt(d.moisture,'%'):'Unavailable');width('moistureBar',valid?d.moisture:0);
 set('temperature',fmt(d.temperature,' °C'));set('humidity',fmt(d.humidity,'%'));width('humidityBar',d.humidity);
 set('pump',pump===null?'—':pump?'ON':'OFF');$('pump').style.color=pump?'#23744c':'#162e25';set('pumpNote',pump===null?'Unknown':pump?'Irrigation active':'No water being pumped');
 const rgb=[d.red_hz,d.green_hz,d.blue_hz], max=Math.max(1,...rgb.map(v=>finite(v)?v:0));
 ['red','green','blue'].forEach((k,i)=>{set(k,finite(rgb[i])?rgb[i]+' Hz':'—');width(k[0]+'bar',rgb[i]/max*100)});
 set('colour',d.colour||'Unknown');
 badge('rgbStatus',d.colour_valid?'Reading':'Check sensor',d.colour_valid?'online':'offline');
 $('rgbNotice').className='notice'+(d.colour_valid?' good':'');
 set('rgbNotice',d.colour_valid?'All three channels have nonzero frequencies.':'Missing colour frequency. Check OUT → GPIO 27, OE → GND, 3.3 V and common GND.');
 const ready=d.experimental_crop&&d.experimental_crop!=='Insufficient sensor data';
 badge('modelState',ready?(d.prediction_model==='full'?'Full-input prediction':'Reduced-input prediction'):'Waiting for inputs',ready?'online':'');
 set('crop',ready?d.experimental_crop:'Prediction unavailable');
 set('cropNote',ready?(d.prediction_model==='full'?'Uses all five inputs.':'Uses only available inputs: '+(d.prediction_inputs||[]).join(', ')+'. Missing readings are not estimated; reduced-input result is less informative.'):'Temperature or humidity is unavailable. Check DHT11.');
 set('raw',d.raw??'—');set('digital',d.digital??'—');set('valid',valid?'Analog valid':d.soil_source==='Digital only'?'Digital only':d.raw>=4075?'ADC saturated':'Unavailable');set('wifi',d.wifi===true?'Connected':d.wifi===false?'Offline':'Unknown');
 set('timestamp',finite(d.timestamp)&&d.timestamp>1700000000?new Date(d.timestamp*1000).toLocaleString():'Not synchronized');
 set('lastUpdate',new Date().toLocaleTimeString());
 history.push({time:Date.now(),moisture:valid?d.moisture:null,temperature:d.temperature,humidity:d.humidity,pump:d.pump,condition:d.condition,red_hz:d.red_hz,green_hz:d.green_hz,blue_hz:d.blue_hz,crop:ready?d.experimental_crop:''});
 history=history.filter(s=>Date.now()-s.time<=900000);chart();
}
async function update(){
 if(busy)return;busy=true;$('refresh').disabled=true;
 try{const res=await fetch('/api',{cache:'no-store'}),d=await res.json();if(!res.ok)throw Error(d.error||'Live data unavailable');render(d)}
 catch(e){connected=false;controlButtons();badge('connection','Connection lost','offline');set('alert','Live readings unavailable. '+e.message+' Last displayed readings may be stale.');$('alert').classList.add('visible');$('readings').classList.add('stale');chart()}
 finally{busy=false;$('refresh').disabled=false}
}
$('refresh').onclick=update;$('range').onchange=chart;window.addEventListener('resize',chart);
$('download').onclick=()=>{
 if(!history.length){alert('No live samples to export yet.');return}
 const keys=['timestamp','moisture','temperature','humidity','pump','condition','red_hz','green_hz','blue_hz','crop'];
 const quote=v=>'"'+String(v??'').replaceAll('"','""')+'"';
 const lines=[keys.join(','),...history.map(s=>keys.map(k=>quote(k==='timestamp'?new Date(s.time).toISOString():s[k])).join(','))];
 const url=URL.createObjectURL(new Blob([lines.join('\r\n')],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download='agriculture_readings.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
};
update();setInterval(update,2000);chart();
</script></body></html>"""

@app.get("/")
def home():
    return render_template_string(PAGE, esp_url=ESP_URL)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
