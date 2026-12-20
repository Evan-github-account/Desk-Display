// Desk Display: clock + SHT31 temperature/humidity + Taiwan/US stock quotes.
//
// First boot (or Wi-Fi unreachable): the device opens an access point
// "DeskDisplay-Setup"; a phone joining it gets the settings page (captive
// portal, also at http://192.168.4.1). Once online, the same page is at
// http://deskdisplay.local on the LAN. Settings: Wi-Fi, Finnhub API key
// (free at finnhub.io, needed for US quotes) and the TW / US symbol lists.
// Hold BOOT while powering up to force setup mode and re-calibrate touch.
//
// Pages: CLOCK (big time + temperature/humidity) -> TW -> US. A market page has
// the time in its header, the market's first symbol as a headline card and the
// rest as a watchlist (UI_LIST_ROWS per screen). Auto cycle: clock CLOCK_PAGE_MS,
// each watchlist screen MARKET_PAGE_MS. Touch: tap the header = clock, tap
// anywhere else = next screen / next page. Markets with no symbols are skipped.
// Long-press (1 s) anywhere = brightness mode AUTO / FULL / NIGHT.
//
// SIMULATION (env:wokwi): no touch, fake SHT31 readings, joins "Wokwi-GUEST"
// directly (no setup portal). US quotes need FINNHUB_KEY set in the environment
// when building:  set FINNHUB_KEY=xxxx  then  pio run -e wokwi

#include <Adafruit_SHT31.h>
#include <Preferences.h>
#include <TFT_eSPI.h>
#include <WiFi.h>
#include <Wire.h>

#include "config.h"
#include "portal.h"
#include "stocks.h"
#include "ui.h"

static TFT_eSPI tft;
static Adafruit_SHT31 sht;
static Preferences prefs;

static bool sensorOk = false;
static float tempC = NAN, humPct = NAN;

enum Brightness { BR_AUTO, BR_FULL, BR_NIGHT, BR_COUNT };
static Brightness brMode = BR_AUTO;
static const char* BR_LABEL[] = {"AUTO", "FULL", "NIGHT"};
static float ambientEma = 2000;

static Quote quotes[MAX_QUOTES];
static int nQuotes = 0;                 // refreshed at every redraw
static Page page = PAGE_CLOCK;
static int listPage = 0;
static uint32_t pageSince = 0;
static bool redraw = true;

static bool pageUsable(Page p) {
    if (p == PAGE_CLOCK) return true;
    return uiMarketCount(quotes, nQuotes, p == PAGE_TW) > 0;
}

static void showPage(Page p) {
    page = p;
    listPage = 0;
    pageSince = millis();
    redraw = true;
}

// Next watchlist screen, or the next page (clock -> TW -> US -> clock).
static void advance() {
    if (page != PAGE_CLOCK && listPage + 1 < uiListPages(quotes, nQuotes, page == PAGE_TW)) {
        listPage++;
        pageSince = millis();
        redraw = true;
        return;
    }
    Page p = page;
    do p = (Page)((p + 1) % PAGE_COUNT);
    while (!pageUsable(p));
    showPage(p);
}

// ---------------------------------------------------------------- backlight
constexpr int BL_CH = 0;

static void backlightBegin() {
    ledcSetup(BL_CH, 5000, 8);
    ledcAttachPin(PIN_BL, BL_CH);
    ledcWrite(BL_CH, 200);
}

static void backlightUpdate() {
    ambientEma = ambientEma * 0.9f + analogRead(PIN_LDR) * 0.1f;  // brighter room -> higher ADC
    int duty;
    switch (brMode) {
        case BR_FULL: duty = 255; break;
        case BR_NIGHT: duty = 8; break;
        default: duty = constrain(map((long)ambientEma, 150, 3000, 12, 255), 12, 255);
    }
    ledcWrite(BL_CH, duty);
}

// ---------------------------------------------------------------- touch
static void touchSetup(bool forceCal) {
#if SIMULATION
    return;  // Wokwi has no XPT2046
#endif
    uint16_t cal[5];
    prefs.begin("desk", false);
    bool have = prefs.getBytesLength("touch") == sizeof(cal);
    if (have && !forceCal) {
        prefs.getBytes("touch", cal, sizeof(cal));
    } else {
        tft.fillScreen(TFT_BLACK);
        tft.setTextColor(TFT_WHITE, TFT_BLACK);
        tft.setTextDatum(MC_DATUM);
        tft.drawString("Touch the corners as indicated", tft.width() / 2, tft.height() / 2, 2);
        tft.calibrateTouch(cal, TFT_MAGENTA, TFT_BLACK, 15);
        prefs.putBytes("touch", cal, sizeof(cal));
    }
    prefs.end();
    tft.setTouch(cal);
}

static void onTap(uint16_t x, uint16_t y) {
    if (page != PAGE_CLOCK && y < UI_HEADER_H) showPage(PAGE_CLOCK);
    else advance();
}

static void handleTouch() {
#if SIMULATION
    return;
#endif
    static bool pressing = false, longFired = false;
    static uint32_t pressStart = 0, lastSeen = 0;
    static uint16_t px = 0, py = 0;
    uint16_t x, y;
    uint32_t ms = millis();
    if (tft.getTouch(&x, &y)) {
        lastSeen = ms;
        if (!pressing) {
            pressing = true;
            longFired = false;
            pressStart = ms;
            px = x;
            py = y;
        } else if (!longFired && ms - pressStart >= 1000) {
            longFired = true;
            brMode = (Brightness)((brMode + 1) % BR_COUNT);
            redraw = true;
        }
    } else if (pressing && ms - lastSeen > 60) {   // released (60 ms debounce for resistive touch)
        pressing = false;
        if (!longFired) onTap(px, py);
    }
}

// ---------------------------------------------------------------- Wi-Fi + settings
static Settings cfg;

// Returns true when connected as a station; otherwise the setup AP is running.
static bool wifiSetup(bool forcePortal) {
    settingsLoad(cfg);
#if SIMULATION
    cfg.ssid = "Wokwi-GUEST";
    cfg.pass = "";
    cfg.key = SIM_FINNHUB_KEY;
    cfg.tw = DEFAULT_TW_SYMBOLS;
    cfg.us = DEFAULT_US_SYMBOLS;
    forcePortal = false;
#endif
    if (!forcePortal && cfg.ssid.length()) {
        uiMessage("Connecting", cfg.ssid.c_str());
        WiFi.mode(WIFI_STA);
        WiFi.setHostname(MDNS_NAME);
#if SIMULATION
        WiFi.begin(cfg.ssid.c_str(), cfg.pass.c_str(), 6);  // Wokwi AP is on channel 6
#else
        WiFi.begin(cfg.ssid.c_str(), cfg.pass.c_str());
#endif
        uint32_t t0 = millis();
        while (WiFi.status() != WL_CONNECTED && millis() - t0 < 20000) delay(200);
        if (WiFi.status() == WL_CONNECTED) {
            WiFi.setAutoReconnect(true);
            portalBeginSTA();
            return true;
        }
    }
    portalBeginAP();
    return false;
}

static void showSetupScreen() {
    uiMessage("Wi-Fi setup", "Join Wi-Fi \"DeskDisplay-Setup\"", "then open http://192.168.4.1");
}

// ---------------------------------------------------------------- sensor
static void sensorUpdate() {
#if SIMULATION
    float m = millis() / 60000.0f;  // slow drift so the numbers visibly change
    tempC = 24.5f + 1.5f * sinf(m * 0.7f);
    humPct = 58.0f + 6.0f * sinf(m * 0.3f + 1.0f);
    return;
#endif
    if (!sensorOk) return;
    float t = sht.readTemperature(), h = sht.readHumidity();
    if (isnan(t) || isnan(h)) return;
    tempC = t + TEMP_OFFSET_C;
    humPct = constrain(h + HUM_OFFSET_PCT, 0.0f, 100.0f);
}

// ---------------------------------------------------------------- main
void setup() {
    Serial.begin(115200);
    pinMode(PIN_BOOT, INPUT_PULLUP);
    pinMode(PIN_LED, OUTPUT);
    digitalWrite(PIN_LED, HIGH);
    delay(50);
    bool bootHeld = digitalRead(PIN_BOOT) == LOW;

    analogReadResolution(12);
    backlightBegin();
    tft.init();
    tft.setRotation(SCREEN_ROTATION);
    tft.fillScreen(TFT_BLACK);
    uiBegin(tft);
    touchSetup(bootHeld);

    Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
#if SIMULATION
    sensorOk = true;
#else
    sensorOk = sht.begin(0x44);  // ADDR tied to GND
#endif
    Serial.printf("[sht31] %s\n", sensorOk ? "ok" : "not found");
    sensorUpdate();

    if (wifiSetup(bootHeld)) {
        configTzTime(TZ_INFO, NTP1, NTP2, NTP3);
        stocksBegin(cfg.tw, cfg.us, cfg.key);
    } else {
        showSetupScreen();
    }
    digitalWrite(PIN_LED, LOW);
}

void loop() {
    static uint32_t lastSensor = 0, lastDraw = 0, lastBl = 0;
    uint32_t ms = millis();

    portalLoop();
    if (portalIsAP()) {          // setup mode: just serve the page
        backlightUpdate();
        digitalWrite(PIN_LED, (ms / 250) % 2);
        delay(5);
        return;
    }
    handleTouch();
    if (ms - lastBl >= 100) {
        lastBl = ms;
        backlightUpdate();
    }
    if (ms - lastSensor >= SENSOR_PERIOD_MS) {
        lastSensor = ms;
        sensorUpdate();
    }

    // page rotation
    if (AUTO_PAGE_CYCLE && ms - pageSince >= (page == PAGE_CLOCK ? CLOCK_PAGE_MS : MARKET_PAGE_MS)) advance();

    // redraw once per second, or immediately on a change
    if (ms - lastDraw >= 1000 || redraw) {
        lastDraw = ms;
        redraw = false;
        UiState s;
        s.page = page;
        s.now = time(nullptr);
        s.timeValid = s.now > 1700000000;
        s.tempC = tempC;
        s.humPct = humPct;
        s.sensorOk = sensorOk && !isnan(tempC);
        s.rssi = WiFi.status() == WL_CONNECTED ? WiFi.RSSI() : 0;
        nQuotes = stocksSnapshot(quotes, MAX_QUOTES);
        s.quoteCount = nQuotes;
        s.quotes = quotes;
        s.listPage = listPage;
        s.brightnessLabel = BR_LABEL[brMode];
        uiDraw(s);
        digitalWrite(PIN_LED, s.rssi == 0 && (ms / 500) % 2);  // blink when offline
    }
    delay(10);
}
