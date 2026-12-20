#include "portal.h"

#include <DNSServer.h>
#include <ESPmDNS.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>

#include "config.h"

static WebServer server(80);
static DNSServer dns;
static bool g_ap = false;
static bool g_started = false;
static uint32_t g_rebootAt = 0;

// ---------------------------------------------------------------- settings
void settingsLoad(Settings& s) {
    Preferences p;
    p.begin("desk", true);
    s.ssid = p.getString("ssid", "");
    s.pass = p.getString("pass", "");
    s.key = p.getString("key", "");
    s.tw = p.getString("tw", DEFAULT_TW_SYMBOLS);
    s.us = p.getString("us", DEFAULT_US_SYMBOLS);
    p.end();
}

// ---------------------------------------------------------------- page
static const char PAGE[] PROGMEM = R"HTML(<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Desk Display setup</title>
<style>
:root{--bg:#0a0c12;--card:#1a1e2a;--line:#2a3142;--text:#ebeef5;--dim:#828a9c;--acc:#00bea0}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.5 system-ui,-apple-system,sans-serif}
main{max-width:480px;margin:0 auto;padding:20px 16px 40px}
h1{font-size:22px;margin:4px 0 2px}p.sub{color:var(--dim);margin:0 0 18px;font-size:14px}
section{background:var(--card);border-radius:14px;padding:16px;margin-bottom:14px}
h2{font-size:15px;margin:0 0 10px;color:var(--acc)}
label{display:block;font-size:13px;color:var(--dim);margin:10px 0 4px}
input,select,textarea{width:100%;padding:11px 12px;border-radius:10px;border:1px solid var(--line);background:#11141c;color:var(--text);font-size:16px}
textarea{min-height:64px;resize:vertical;font-family:ui-monospace,monospace;font-size:14px}
.row{display:flex;gap:8px}.row>*{flex:1}
button{width:100%;padding:13px;border:0;border-radius:12px;background:var(--acc);color:#04120f;font-size:17px;font-weight:600;margin-top:6px}
button.ghost{background:transparent;border:1px solid var(--line);color:var(--text);font-size:14px;padding:10px;margin:0}
.hint{font-size:12px;color:var(--dim);margin-top:4px}
#msg{text-align:center;color:var(--acc);min-height:24px}
a{color:var(--acc)}
</style></head><body><main>
<h1>Desk Display setup</h1>
<p class="sub" id="status">Loading…</p>
<form id="f">
<section><h2>Wi-Fi</h2>
<label for="ssid">Network name (SSID)</label>
<div class="row"><select id="list"><option value="">Scanning…</option></select>
<button type="button" class="ghost" id="rescan" style="flex:0 0 84px">Rescan</button></div>
<input id="ssid" name="ssid" placeholder="or type the SSID" autocomplete="off" style="margin-top:8px">
<label for="pass">Password</label>
<input id="pass" name="pass" type="password" placeholder="leave empty = keep the current password">
<div class="hint">2.4 GHz networks only.</div>
</section>
<section><h2>Stocks</h2>
<label for="tw">Taiwan stocks</label>
<textarea id="tw" name="tw"></textarea>
<div class="hint">Format: <code>market_code:label</code>, separated by commas. Use tse for listed and otc for OTC stocks; t00 = TAIEX, o00 = OTC index. Labels must use English letters and digits. <b>The first one is shown as the main index</b>, the rest as the watchlist.</div>
<label for="us">US stocks</label>
<textarea id="us" name="us"></textarea>
<div class="hint">For example <code>SPY,QQQ,AAPL,NVDA</code>. <b>The first one is shown as the main index</b> (the free plan has no indices, so use an ETF such as SPY), the rest as the watchlist.</div>
<label for="key">Finnhub API Key</label>
<input id="key" name="key" placeholder="leave empty = keep the current key" autocomplete="off">
<div class="hint">Needed for US quotes; get one free at <a href="https://finnhub.io/register" target="_blank">finnhub.io</a>.<span id="keystate"></span></div>
</section>
<button type="submit">Save and restart</button>
<p id="msg"></p>
</form>
</main>
<script>
const $=id=>document.getElementById(id);
async function load(){
  const c=await (await fetch('/config')).json();
  $('ssid').value=c.ssid; $('tw').value=c.tw; $('us').value=c.us;
  $('keystate').textContent=c.hasKey?' Currently set.':' Not set yet.';
  $('status').textContent=c.ap?'Setup mode: after saving, the device restarts and joins your Wi-Fi.'
    :'Connected to "'+c.ssid+'", IP '+c.ip+'. This page is also at http://deskdisplay.local';
}
async function scan(){
  $('list').innerHTML='<option value="">Scanning…</option>';
  for(let i=0;i<15;i++){
    const r=await (await fetch('/scan')).json();
    if(!r.scanning){
      const seen=new Set();
      $('list').innerHTML='<option value="">Choose a network…</option>'+r.networks
        .filter(n=>n.ssid&&!seen.has(n.ssid)&&seen.add(n.ssid))
        .map(n=>`<option value="${n.ssid.replace(/"/g,'&quot;')}">${n.ssid.replace(/</g,'&lt;')} (${n.rssi} dBm)${n.open?'':' 🔒'}</option>`).join('');
      return;
    }
    await new Promise(r=>setTimeout(r,1000));
  }
  $('list').innerHTML='<option value="">Scan failed, try again</option>';
}
$('list').onchange=e=>{if(e.target.value)$('ssid').value=e.target.value};
$('rescan').onclick=scan;
$('f').onsubmit=async e=>{
  e.preventDefault();
  if(!$('ssid').value){$('msg').textContent='Choose or type a Wi-Fi name';return}
  $('msg').textContent='Saving…';
  const r=await fetch('/save',{method:'POST',body:new URLSearchParams(new FormData($('f')))});
  $('msg').textContent=r.ok?'Saved. The device is restarting; you can switch your phone back to your usual Wi-Fi.':'Saving failed';
};
load(); scan();
</script></body></html>
)HTML";

// ---------------------------------------------------------------- handlers
static String jsonEscape(const String& s) {
    String o;
    o.reserve(s.length() + 8);
    for (char c : s) {
        if (c == '"' || c == '\\') { o += '\\'; o += c; }
        else if ((uint8_t)c < 0x20) o += ' ';
        else o += c;
    }
    return o;
}

static void handleRoot() { server.send_P(200, "text/html; charset=utf-8", PAGE); }

static void handleConfig() {
    Settings s;
    settingsLoad(s);
    String j = "{\"ssid\":\"" + jsonEscape(s.ssid) + "\",\"tw\":\"" + jsonEscape(s.tw) +
               "\",\"us\":\"" + jsonEscape(s.us) + "\",\"hasKey\":" + (s.key.length() ? "true" : "false") +
               ",\"ap\":" + (g_ap ? "true" : "false") + ",\"ip\":\"" + WiFi.localIP().toString() + "\"}";
    server.send(200, "application/json", j);
}

static void handleScan() {
    int n = WiFi.scanComplete();
    if (n == WIFI_SCAN_FAILED) {
        WiFi.scanNetworks(true);
        server.send(200, "application/json", "{\"scanning\":true}");
        return;
    }
    if (n == WIFI_SCAN_RUNNING) {
        server.send(200, "application/json", "{\"scanning\":true}");
        return;
    }
    String j = "{\"scanning\":false,\"networks\":[";
    for (int i = 0; i < n; i++) {
        if (i) j += ',';
        j += "{\"ssid\":\"" + jsonEscape(WiFi.SSID(i)) + "\",\"rssi\":" + String(WiFi.RSSI(i)) +
             ",\"open\":" + (WiFi.encryptionType(i) == WIFI_AUTH_OPEN ? "true" : "false") + "}";
    }
    j += "]}";
    WiFi.scanDelete();       // next request starts a fresh scan
    server.send(200, "application/json", j);
}

static void handleSave() {
    Preferences p;
    p.begin("desk", false);
    String ssid = server.arg("ssid");
    ssid.trim();
    if (ssid.length()) {
        if (ssid != p.getString("ssid", "")) p.putString("pass", "");  // new network: drop old password
        p.putString("ssid", ssid);
    }
    if (server.arg("pass").length()) p.putString("pass", server.arg("pass"));
    if (server.arg("key").length()) {
        String k = server.arg("key");
        k.trim();
        p.putString("key", k);
    }
    String tw = server.arg("tw"), us = server.arg("us");
    tw.trim();
    us.trim();
    p.putString("tw", tw.length() ? tw : String(DEFAULT_TW_SYMBOLS));
    p.putString("us", us);
    p.end();
    server.send(200, "text/plain", "ok");
    g_rebootAt = millis() + 1500;
}

// Captive portal: send every unknown URL (OS connectivity checks included) to the page.
static void handleNotFound() {
    if (g_ap) {
        server.sendHeader("Location", "http://192.168.4.1/", true);
        server.send(302, "text/plain", "");
    } else {
        server.send(404, "text/plain", "not found");
    }
}

static void startServer() {
    if (g_started) return;
    server.on("/", HTTP_GET, handleRoot);
    server.on("/config", HTTP_GET, handleConfig);
    server.on("/scan", HTTP_GET, handleScan);
    server.on("/save", HTTP_POST, handleSave);
    server.onNotFound(handleNotFound);
    server.begin();
    g_started = true;
}

void portalBeginAP() {
    g_ap = true;
    WiFi.mode(WIFI_AP_STA);  // STA side lets us scan while the AP is up
    WiFi.softAP(AP_SSID);
    delay(100);
    dns.setErrorReplyCode(DNSReplyCode::NoError);
    dns.start(53, "*", WiFi.softAPIP());
    WiFi.scanNetworks(true);
    startServer();
    Serial.printf("[portal] AP \"%s\" at %s\n", AP_SSID, WiFi.softAPIP().toString().c_str());
}

void portalBeginSTA() {
    g_ap = false;
    if (MDNS.begin(MDNS_NAME)) MDNS.addService("http", "tcp", 80);
    startServer();
    Serial.printf("[portal] settings at http://%s.local  (%s)\n", MDNS_NAME, WiFi.localIP().toString().c_str());
}

void portalLoop() {
    if (g_ap) dns.processNextRequest();
    if (g_started) server.handleClient();
    if (g_rebootAt && (int32_t)(millis() - g_rebootAt) >= 0) ESP.restart();
}

bool portalIsAP() { return g_ap; }
