#include <WiFi.h>
#include <WebServer.h>
#include <DHT.h>
#include <ArduinoJson.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <time.h>
#include "roots.h"

// Fill in your existing private configuration; do not publish credentials.
const char* SSID = "OnePlus Nord CE 2 Lite 5G";
const char* PASS = "AKTM@2231";
const char* DB = "https://st-d5d95-default-rtdb.firebaseio.com";
const char* API_KEY = "AIzaSyComsCnSr9F-Tjs5IWAP94n2CksPYKGBz8";
const char* EMAIL = "muvvalapraneeth@gmail.com";
const char* PASSWORD = "AKTM@2231";
const char* BOT = "9187398551:AAEnEVqsT8ZSQGUgsdNhbD-UmRmaCEBkXzM";
const char* CHAT = "5894540112";

const char *CONTROL_KEY = "YourPrivateControlKey123"; // set a unique secret; must match Python environment
const char* AP_PASSWORD = "AgriExpo2026"; // change for your private demo

// constexpr int SOIL_AO=34, SOIL_DO=25, DHT_PIN=4;
constexpr int SOIL_AO=35, SOIL_DO=32, DHT_PIN=4;
constexpr int S0=18, S1=19, S2=21, S3=22, COLOR_OUT=27;
constexpr int RELAY=26, RELAY_ON=LOW, RELAY_OFF=HIGH;
constexpr int DRY=3200, WET=1300; // calibrate after checking dry/wet raw values
// Enable ONLY after testing DO changes HIGH in dry soil and LOW in wet soil.
// Saturated AO alone cannot distinguish dry soil from disconnected/faulty wiring.
constexpr bool ALLOW_DIGITAL_FALLBACK=false;
constexpr int DO_DRY_LEVEL=HIGH; // reverse if actual module is opposite
constexpr float DRY_THRESHOLD=30.0f, WET_THRESHOLD=55.0f;
constexpr uint32_t SENSOR_TIMEOUT=4000;
DHT dht(DHT_PIN,DHT11);
WebServer server(80);
SemaphoreHandle_t stateLock;
QueueHandle_t alerts;
bool controlReady=false;
struct State {
  float moisture=0, temperature=NAN, humidity=NAN;
  int raw=0, digital=0, red=0, green=0, blue=0;
  bool valid=false, pump=false, manual=false, sampled=false;
  uint32_t sampledAt=0, started=0, dropped=0;
};
State s;
struct PumpEvent { bool on, manual; float moisture; const char* reason; time_t timestamp; };
// Explicit prototypes avoid Arduino auto-prototype issues with custom types.
bool fresh(const State& v, uint32_t now);
String colourName(const State& v);
bool digitalFallback(const State& v, uint32_t now);
bool autoDry(const State& v, uint32_t now);
bool fresh(const State& v, uint32_t now) {
  return v.sampled && v.valid && now-v.sampledAt<SENSOR_TIMEOUT;
}
bool digitalFallback(const State& v, uint32_t now) {
  return ALLOW_DIGITAL_FALLBACK && v.sampled && now-v.sampledAt<SENSOR_TIMEOUT && v.raw>=4075;
}
bool autoDry(const State& v, uint32_t now) {
  if(fresh(v,now)) return v.moisture<DRY_THRESHOLD;
  return digitalFallback(v,now) && v.digital==DO_DRY_LEVEL;
}
// Called only while holding stateLock. Events are created ONLY on relay changes.
void setPump(bool on, const char* reason) {
  if(s.pump==on) return;
  s.pump=on;
  digitalWrite(RELAY,on?RELAY_ON:RELAY_OFF);
  if(on) s.started=millis();
  PumpEvent event{on,s.manual,fresh(s,millis())?s.moisture:NAN,reason,time(nullptr)};
  if(strlen(BOT)&&strlen(CHAT)&&xQueueSend(alerts,&event,0)!=pdTRUE) s.dropped++;
  Serial.printf("PUMP %s\n",on?"ON":"OFF");
}
// Dedicated controller task: irrigation runs independently of cloud requests.
// Manual mode latches ON until explicit stop or mode change.
void pumpTask(void*) {
  for(;;) {
    xSemaphoreTake(stateLock,portMAX_DELAY);
    uint32_t now=millis();
    // Manual mode is independent of soil readings. No timeout or cooldown.
    // Auto runs only with a supported dry indication; invalid/stale samples stop it.
    if(!s.manual){
      bool dry=autoDry(s,now);
      if(s.pump && !dry) setPump(false,"Auto: soil not dry or sensor unavailable");
      else if(!s.pump && dry) setPump(true,fresh(s,now)?"Dry soil":"Dry soil (digital fallback)");
    }
    xSemaphoreGive(stateLock);
    vTaskDelay(pdMS_TO_TICKS(20));
  }
}
int readColour(int a,int b) {
  digitalWrite(S2,a); digitalWrite(S3,b); delay(8);
  unsigned long lo=pulseIn(COLOR_OUT,LOW,40000);
  unsigned long hi=pulseIn(COLOR_OUT,HIGH,40000);
  return lo&&hi ? int(1000000UL/(lo+hi)) : 0;
}
String colourName(const State& v) {
  if(!v.red||!v.green||!v.blue) return "Unknown";
  if(v.red>1.2*v.green && v.red>1.2*v.blue) return "Red dominant";
  if(v.green>1.2*v.red && v.green>1.2*v.blue) return "Green dominant";
  if(v.blue>1.2*v.red && v.blue>1.2*v.green) return "Blue dominant";
  return "Mixed colour";
}
String snapshot() {
  xSemaphoreTake(stateLock,portMAX_DELAY);
  State v=s;
  xSemaphoreGive(stateLock);
  uint32_t now=millis();
  bool ok=fresh(v,now);
  JsonDocument j;
  j["valid"]=ok;
  if(ok) j["moisture"]=v.moisture; else j["moisture"]=nullptr;
  j["raw"]=v.raw; j["digital"]=v.digital;
  bool fallback=digitalFallback(v,now);
  j["adc_saturated"]=v.sampled && v.raw>=4075;
  j["soil_source"]=ok?"Analog":fallback?"Digital only":"Unavailable";
  j["digital_fallback_enabled"]=ALLOW_DIGITAL_FALLBACK;
  j["condition"]=ok?(v.moisture<DRY_THRESHOLD?"Dry":v.moisture<WET_THRESHOLD?"Moderate":"Wet"):
      fallback?(v.digital==DO_DRY_LEVEL?"Dry (digital)":"Not dry (digital)"):
      v.sampled&&v.raw>=4075?"ADC saturated":"Sensor unavailable";
  j["auto_dry"]=autoDry(v,now);
  if(isnan(v.temperature)) j["temperature"]=nullptr; else j["temperature"]=v.temperature;
  if(isnan(v.humidity)) j["humidity"]=nullptr; else j["humidity"]=v.humidity;
  j["red_hz"]=v.red; j["green_hz"]=v.green; j["blue_hz"]=v.blue;
  j["colour"]=colourName(v); j["pump"]=v.pump; j["mode"]=v.manual?"Manual":"Auto";
  j["wifi"]=WiFi.status()==WL_CONNECTED;
  j["controller_ready"]=controlReady;
  j["pump_runtime_seconds"]=v.pump?(now-v.started)/1000:0;
  j["dropped_alerts"]=v.dropped;
  if(time(nullptr)>1700000000) j["timestamp"]=time(nullptr); else j["timestamp"]=nullptr;
  String out; serializeJson(j,out); return out;
}
String httpsRequest(const String& url,const String& body,const char* ca,const char* method,int& code) {
  code=0;
  if(WiFi.status()!=WL_CONNECTED||time(nullptr)<1700000000||!strlen(ca)) return "";
  WiFiClientSecure client; client.setCACert(ca); client.setHandshakeTimeout(8);
  HTTPClient http; http.setConnectTimeout(5000); http.setTimeout(5000);
  if(!http.begin(client,url)) return "";
  http.addHeader("Content-Type","application/json");
  code=http.sendRequest(method,body);
  String res=code>=200&&code<300?http.getString():"";
  http.end(); return res;
}
void cloudTask(void*) {
  String token="";
  uint32_t authAt=0, lastAuthTry=0, lastUpload=0, lastAlertTry=0;
  bool authTried=false, alertTried=false;
  for(;;) {
    if(WiFi.status()==WL_CONNECTED && time(nullptr)>1700000000) {
      uint32_t now=millis();
      PumpEvent event;
      // Preserve even short pump cycles using queued transition events.
      if(strlen(BOT)&&strlen(CHAT)&&strlen(TELEGRAM_CA) &&
         xQueuePeek(alerts,&event,0)==pdTRUE &&
         (!alertTried||now-lastAlertTry>=10000)) {
        lastAlertTry=now; alertTried=true;
        String msg=String("SMART AGRICULTURE\nPump: ")+(event.on?"ON":"OFF");
        msg+="\nMode: "; msg+=event.manual?"Manual":"Auto";
        msg+="\nSoil moisture: "; if(isnan(event.moisture)) msg+="Unavailable"; else {msg+=String(event.moisture,1);msg+="% (last reading)";}
        msg+="\nReason: "; msg+=event.reason;
        if(event.timestamp>1700000000) {
          struct tm tmUtc; gmtime_r(&event.timestamp,&tmUtc);
          char stamp[32]; strftime(stamp,sizeof(stamp),"%Y-%m-%d %H:%M:%S UTC",&tmUtc);
          msg+="\nEvent: "; msg+=stamp;
        }
        JsonDocument j; j["chat_id"]=CHAT; j["text"]=msg;
        String body; serializeJson(j,body); int code;
        String res=httpsRequest(String("https://api.telegram.org/bot")+BOT+"/sendMessage",body,TELEGRAM_CA,"POST",code);
        JsonDocument result;
        if(code>=200&&code<300&&!deserializeJson(result,res)&&result["ok"].as<bool>()) {
          xQueueReceive(alerts,&event,0); alertTried=false;
          Serial.println("Telegram pump alert sent");
        } else Serial.printf("Telegram HTTP: %d\n",code);
      }
      if(strlen(DB)&&strlen(API_KEY)&&strlen(EMAIL)&&strlen(PASSWORD)&&strlen(GOOGLE_CA)) {
        now=millis();
        if((token.isEmpty()||now-authAt>3000000UL)&&(!authTried||now-lastAuthTry>=15000)) {
          lastAuthTry=now; authTried=true;
          JsonDocument j; j["email"]=EMAIL; j["password"]=PASSWORD; j["returnSecureToken"]=true;
          String body; serializeJson(j,body); int code;
          String res=httpsRequest(String("https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=")+API_KEY,body,GOOGLE_CA,"POST",code);
          JsonDocument result;
          if(!deserializeJson(result,res)) {
            String newToken=result["idToken"]|"";
            if(!newToken.isEmpty()){token=newToken;authAt=millis();Serial.println("Firebase authentication successful");}
          } else Serial.printf("Firebase auth HTTP: %d\n",code);
        }
        if(!token.isEmpty()&&millis()-lastUpload>=5000) {
          lastUpload=millis(); int code;
          httpsRequest(String(DB)+"/agriculture/current.json?auth="+token,snapshot(),GOOGLE_CA,"PUT",code);
          if(code>=200&&code<300) Serial.println("Firebase updated");
          else { Serial.printf("Firebase HTTP: %d\n",code); if(code==401)token=""; }
        }
      }
    }
    vTaskDelay(pdMS_TO_TICKS(200));
  }
}
const char PAGE[] PROGMEM=R"HTML(<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Smart Agriculture – ESP32</title><style>body{font:16px system-ui;background:#f2f6f0;color:#173d2e;max-width:880px;margin:auto;padding:22px}header,section{background:white;border:1px solid #dce8dd;border-radius:15px;padding:20px;margin-bottom:15px}header{background:#174d36;color:white}h1,h2{margin:0 0 12px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}article{background:#f0f6ed;padding:15px;border-radius:10px}article b{display:block;font-size:23px;margin-top:7px}button{font:inherit;padding:10px 14px;margin:5px;background:#23744c;border:0;color:white;border-radius:8px}button.stop{background:#a72c24}button:disabled{opacity:.5}small{color:#637568}</style><header><h1>Smart Agriculture</h1>ESP32 local irrigation dashboard</header><section><h2>Live readings</h2><main id="cards"></main><p id="detail"></p></section><section><h2>Irrigation control</h2><button onclick="cmd('auto')">Automatic</button><button onclick="cmd('manual')">Manual</button><button id="on" onclick="cmd('on')" disabled>Pump ON</button><button class="stop" onclick="cmd('off')">Pump OFF</button><p id="feedback" role="status"></p><small>Auto: stays ON while soil is dry. Manual: stays ON until Pump OFF or switching to Auto with non-dry soil. Manual overrides soil readings; supervise the pump.</small></section><script>const el=id=>document.getElementById(id);let key='',busy=false;async function cmd(mode){if(!key){key=prompt('Enter the CONTROL_KEY from Arduino configuration')||'';if(!key)return}try{let r=await fetch('/control?mode='+mode,{method:'POST',headers:{'X-Control-Key':key}});el('feedback').textContent=await r.text();if(r.status===403)key='';update()}catch{el('feedback').textContent='Connection failed'}}async function update(){if(busy)return;busy=true;try{let r=await fetch('/data',{cache:'no-store'}),d=await r.json();let f=(v,u='')=>v==null?'Unavailable':Number(v).toFixed(1)+u;let vals=[['Moisture',f(d.moisture,'%')],['Temperature',f(d.temperature,' °C')],['Humidity',f(d.humidity,'%')],['Pump',d.pump?'ON':'OFF'],['Mode',d.mode],['Condition',d.condition],['Red',d.red_hz+' Hz'],['Green',d.green_hz+' Hz'],['Blue',d.blue_hz+' Hz'],['Colour',d.colour],['Soil ADC',d.raw]];el('cards').replaceChildren(...vals.map(([k,v])=>{let a=document.createElement('article'),b=document.createElement('b');a.append(k);b.textContent=v;a.append(b);return a}));el('on').disabled=!d.controller_ready||d.mode!=='Manual';el('detail').textContent='Pump runtime: '+d.pump_runtime_seconds+'s | '+(d.wifi?'Wi-Fi connected':'Wi-Fi offline')}catch{el('detail').textContent='Connection lost';el('on').disabled=true}finally{busy=false}}update();setInterval(update,1000);</script></html>)HTML";
void setup() {
  Serial.begin(115200);
  digitalWrite(RELAY,RELAY_OFF); pinMode(RELAY,OUTPUT); digitalWrite(RELAY,RELAY_OFF);
  pinMode(SOIL_AO,INPUT); pinMode(SOIL_DO,INPUT_PULLDOWN);
  pinMode(S0,OUTPUT); pinMode(S1,OUTPUT); pinMode(S2,OUTPUT); pinMode(S3,OUTPUT); pinMode(COLOR_OUT,INPUT);
  digitalWrite(S0,HIGH); digitalWrite(S1,LOW); // 20% frequency scaling
  analogReadResolution(12); analogSetPinAttenuation(SOIL_AO,ADC_11db); dht.begin();
  stateLock=xSemaphoreCreateMutex(); alerts=xQueueCreate(32,sizeof(PumpEvent));
  if(!stateLock||!alerts) {Serial.println("Initialization failed; pump disabled");while(true)delay(1000);}
  controlReady=xTaskCreate(pumpTask,"PumpControl",4096,NULL,3,NULL)==pdPASS;
  if(!controlReady) Serial.println("Pump task failed; pump disabled");
  WiFi.mode(WIFI_AP_STA); WiFi.setAutoReconnect(true); WiFi.softAP("AgriExpo",AP_PASSWORD); WiFi.begin(SSID,PASS);
  configTime(0,0,"pool.ntp.org","time.google.com");
  const char* headers[]={"X-Control-Key"}; server.collectHeaders(headers,1);
  server.on("/",HTTP_GET,[]{server.send_P(200,"text/html",PAGE);});
  server.on("/data",HTTP_GET,[]{server.send(200,"application/json",snapshot());});
  server.on("/control",HTTP_POST,[]{
    if(!strlen(CONTROL_KEY)||server.header("X-Control-Key")!=CONTROL_KEY){server.send(403,"text/plain","Invalid or unconfigured control key");return;}
    String cmd=server.arg("mode"); int code=200; String result;
    xSemaphoreTake(stateLock,portMAX_DELAY);
    if(cmd=="off"){
      s.manual=true; setPump(false,"Manual stop"); result="Manual mode: pump OFF";
    } else if(cmd=="manual"){
      if(!s.manual){s.manual=true;setPump(false,"Switched to manual mode");}
      result=s.pump?"Manual mode: pump ON":"Manual mode: pump OFF";
    } else if(cmd=="auto"){
      s.manual=false;
      if(s.pump && !autoDry(s,millis()))
        setPump(false,"Auto: soil not dry or invalid");
      result="Automatic mode enabled";
    } else if(cmd=="on"){
      if(!controlReady||!s.manual){code=409;result="Blocked: select Manual mode first";}
      else {setPump(true,"Manual start");result="Pump ON. Press Pump OFF to stop.";}
    } else {code=400;result="Invalid command";}
    xSemaphoreGive(stateLock); server.send(code,"text/plain",result);
  });
  server.begin();
  if(xTaskCreate(cloudTask,"Cloud",16384,NULL,1,NULL)!=pdPASS) Serial.println("Cloud task failed");
  Serial.println("Firmware v3 - continuous manual, automatic soil validation, ADC diagnostics");
  Serial.println("Hotspot Dashboard: http://192.168.4.1");
}
void loop() {
  server.handleClient();
  static uint32_t last=0,lastDht=0;
  uint32_t now=millis();
  if(now-last>=1000) {
    last=now; long total=0; for(int i=0;i<20;i++){total+=analogRead(SOIL_AO);delay(2);}
    int raw=total/20; bool valid=raw>20&&raw<4075;
    float moisture=constrain(100.0f*(DRY-raw)/(DRY-WET),0.0f,100.0f);
    xSemaphoreTake(stateLock,portMAX_DELAY);
    s.raw=raw;s.digital=digitalRead(SOIL_DO);s.valid=valid;s.moisture=moisture;s.sampled=true;s.sampledAt=millis();
    xSemaphoreGive(stateLock);
    if(now-lastDht>=2500) {
      lastDht=now; float t=dht.readTemperature(),h=dht.readHumidity();
      xSemaphoreTake(stateLock,portMAX_DELAY);s.temperature=t;s.humidity=h;xSemaphoreGive(stateLock);
    }
    int r=readColour(LOW,LOW),b=readColour(LOW,HIGH),g=readColour(HIGH,HIGH);
    xSemaphoreTake(stateLock,portMAX_DELAY);s.red=r;s.green=g;s.blue=b;xSemaphoreGive(stateLock);
    Serial.println(snapshot());
    if(WiFi.status()==WL_CONNECTED){Serial.print("Dashboard: http://");Serial.println(WiFi.localIP());}
  }
  delay(2);
}
