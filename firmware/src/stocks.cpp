#include "stocks.h"

#include <ArduinoJson.h>
#include <HTTPClient.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>

static Quote g_quotes[MAX_QUOTES];
static int g_count = 0;
static SemaphoreHandle_t g_lock;
static String g_key;

// ---------------------------------------------------------------- time helpers
// Days since 1970-01-01 for a civil date (proleptic Gregorian), H. Hinnant.
static int64_t daysFromCivil(int y, unsigned m, unsigned d) {
    y -= m <= 2;
    const int64_t era = (y >= 0 ? y : y - 399) / 400;
    const unsigned yoe = (unsigned)(y - era * 400);
    const unsigned doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    const unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + (int64_t)doe - 719468;
}

// Day of month of the n-th Sunday (n >= 1) of a month.
static int nthSunday(int year, int month, int n) {
    int64_t d1 = daysFromCivil(year, month, 1);
    int wd = (int)((d1 + 4) % 7);  // 1970-01-01 was Thursday (4); 0 = Sunday
    int first = 1 + (7 - wd) % 7;
    return first + 7 * (n - 1);
}

// Converts UTC epoch to New York local broken-down time (handles US DST rules).
static void nyTime(time_t utc, struct tm* out) {
    struct tm g;
    gmtime_r(&utc, &g);
    int y = g.tm_year + 1900;
    time_t dstStart = (time_t)(daysFromCivil(y, 3, nthSunday(y, 3, 2)) * 86400 + 7 * 3600);  // 2:00 EST
    time_t dstEnd   = (time_t)(daysFromCivil(y, 11, nthSunday(y, 11, 1)) * 86400 + 6 * 3600); // 2:00 EDT
    int offset = (utc >= dstStart && utc < dstEnd) ? -4 * 3600 : -5 * 3600;
    time_t local = utc + offset;
    gmtime_r(&local, out);
}

bool twMarketOpen(time_t now) {
    struct tm t;
    localtime_r(&now, &t);  // system TZ is Asia/Taipei
    if (t.tm_wday == 0 || t.tm_wday == 6) return false;
    int mins = t.tm_hour * 60 + t.tm_min;
    return mins >= 9 * 60 && mins <= 13 * 60 + 35;  // 5 min grace for the closing auction
}

bool usMarketOpen(time_t now) {
    struct tm t;
    nyTime(now, &t);
    if (t.tm_wday == 0 || t.tm_wday == 6) return false;
    int mins = t.tm_hour * 60 + t.tm_min;
    return mins >= 9 * 60 + 30 && mins <= 16 * 60 + 5;
}

// ---------------------------------------------------------------- helpers
static void pushHistory(Quote& q, float price) {
    if (q.histLen == HIST_N) {
        memmove(q.hist, q.hist + 1, sizeof(float) * (HIST_N - 1));
        q.histLen--;
    }
    q.hist[q.histLen++] = price;
}

static void applyPrice(Quote& q, float price, float prevClose, bool marketOpen) {
    q.price = price;
    q.prevClose = prevClose;
    q.change = price - prevClose;
    q.pct = prevClose > 0 ? q.change / prevClose * 100.0f : 0;
    q.valid = price > 0;
    q.updated = time(nullptr);
    if (marketOpen && q.valid) pushHistory(q, price);
}

static float toF(const char* s) {
    if (!s || !*s || *s == '-') return NAN;
    return atof(s);
}

static bool httpGet(const String& url, String& body) {
    WiFiClientSecure client;
    client.setInsecure();  // public market data only; no credentials are sent over this link
    HTTPClient http;
    http.setTimeout(8000);
    if (!http.begin(client, url)) return false;
    http.addHeader("User-Agent", "Mozilla/5.0 (desk-display)");
    int code = http.GET();
    bool ok = code == HTTP_CODE_OK;
    if (ok) body = http.getString();
    else Serial.printf("[stocks] HTTP %d for %s\n", code, url.substring(0, 60).c_str());
    http.end();
    return ok;
}

// ---------------------------------------------------------------- TWSE
static void fetchTW(bool open) {
    String url = "https://mis.twse.com.tw/stock/api/getStockInfo.jsp?json=1&delay=0&ex_ch=";
    bool any = false;
    xSemaphoreTake(g_lock, portMAX_DELAY);
    for (int i = 0; i < g_count; i++) {
        if (!g_quotes[i].tw) continue;
        if (any) url += "%7C";
        url += g_quotes[i].symbol;
        url += ".tw";
        any = true;
    }
    xSemaphoreGive(g_lock);
    if (!any) return;

    String body;
    if (!httpGet(url, body)) return;

    JsonDocument filter;
    JsonObject f = filter["msgArray"].add<JsonObject>();
    for (const char* k : {"c", "ex", "z", "y", "b", "a"}) f[k] = true;
    JsonDocument doc;
    if (deserializeJson(doc, body, DeserializationOption::Filter(filter))) {
        Serial.println("[stocks] TWSE JSON parse error");
        return;
    }

    xSemaphoreTake(g_lock, portMAX_DELAY);
    for (JsonObject m : doc["msgArray"].as<JsonArray>()) {
        String id = String(m["ex"] | "") + "_" + String(m["c"] | "");
        for (int i = 0; i < g_count; i++) {
            Quote& q = g_quotes[i];
            if (!q.tw || id != q.symbol) continue;
            float prev = toF(m["y"]);
            float last = toF(m["z"]);                 // "-" when no trade in the last tick
            if (isnan(last)) last = toF(m["b"]);       // best bid ("p1_p2_..."; atof stops at '_')
            if (isnan(last)) last = toF(m["a"]);       // best ask
            if (isnan(last) && q.valid) last = q.price;
            if (isnan(last)) last = prev;
            if (!isnan(prev) && !isnan(last)) applyPrice(q, last, prev, open);
        }
    }
    xSemaphoreGive(g_lock);
}

// ---------------------------------------------------------------- Finnhub
static void fetchUS(bool open) {
    if (g_key.isEmpty()) return;
    for (int i = 0; i < g_count; i++) {
        char sym[20];
        xSemaphoreTake(g_lock, portMAX_DELAY);
        bool us = !g_quotes[i].tw;
        strlcpy(sym, g_quotes[i].symbol, sizeof(sym));
        xSemaphoreGive(g_lock);
        if (!us) continue;

        String body;
        if (!httpGet(String("https://finnhub.io/api/v1/quote?symbol=") + sym + "&token=" + g_key, body)) continue;
        JsonDocument doc;
        if (deserializeJson(doc, body)) continue;
        float c = doc["c"] | 0.0f, pc = doc["pc"] | 0.0f;
        if (c > 0 && pc > 0) {
            xSemaphoreTake(g_lock, portMAX_DELAY);
            applyPrice(g_quotes[i], c, pc, open);
            xSemaphoreGive(g_lock);
        }
        vTaskDelay(pdMS_TO_TICKS(1100));  // stay well under 60 calls/min
    }
}

// ---------------------------------------------------------------- task
static void resetHistoryIfNewDay(int& lastYday) {
    time_t now = time(nullptr);
    struct tm t;
    localtime_r(&now, &t);
    if (t.tm_yday == lastYday) return;
    lastYday = t.tm_yday;
    xSemaphoreTake(g_lock, portMAX_DELAY);
    for (int i = 0; i < g_count; i++) g_quotes[i].histLen = 0;
    xSemaphoreGive(g_lock);
}

static void stockTask(void*) {
    uint32_t lastTW = 0, lastUS = 0;
    bool firstTW = true, firstUS = true;
    int lastYday = -1;
    for (;;) {
        time_t now = time(nullptr);
        if (WiFi.status() != WL_CONNECTED || now < 1700000000) {  // wait for Wi-Fi + NTP
            vTaskDelay(pdMS_TO_TICKS(1000));
            continue;
        }
        resetHistoryIfNewDay(lastYday);
        uint32_t ms = millis();

        bool tw = twMarketOpen(now);
        if (firstTW || ms - lastTW >= (tw ? TW_REFRESH_OPEN_MS : REFRESH_CLOSED_MS)) {
            fetchTW(tw);
            lastTW = ms;
            firstTW = false;
        }
        bool us = usMarketOpen(now);
        if (firstUS || ms - lastUS >= (us ? US_REFRESH_OPEN_MS : REFRESH_CLOSED_MS)) {
            fetchUS(us);
            lastUS = millis();
            firstUS = false;
        }
        vTaskDelay(pdMS_TO_TICKS(500));
    }
}

static void addQuote(const String& sym, const String& label, bool tw) {
    if (g_count >= MAX_QUOTES || sym.isEmpty()) return;
    Quote& q = g_quotes[g_count++];
    memset(&q, 0, sizeof(q));
    strlcpy(q.symbol, sym.c_str(), sizeof(q.symbol));
    strlcpy(q.label, (label.isEmpty() ? sym : label).c_str(), sizeof(q.label));
    q.tw = tw;
}

// "a:b,c:d" -> calls fn(symbol, label)
static void parseList(const String& list, bool tw) {
    int start = 0;
    while (start < (int)list.length()) {
        int end = list.indexOf(',', start);
        if (end < 0) end = list.length();
        String item = list.substring(start, end);
        item.trim();
        int colon = item.indexOf(':');
        String sym = colon >= 0 ? item.substring(0, colon) : item;
        String label = colon >= 0 ? item.substring(colon + 1) : "";
        sym.trim();
        label.trim();
        if (tw) {
            sym.toLowerCase();
            if (sym.indexOf('_') < 0) sym = "tse_" + sym;
            if (label.isEmpty()) label = sym.substring(4);
        } else {
            sym.toUpperCase();
        }
        addQuote(sym, label, tw);
        start = end + 1;
    }
}

void stocksBegin(const String& twList, const String& usList, const String& finnhubKey) {
    g_lock = xSemaphoreCreateMutex();
    g_key = finnhubKey;
    g_key.trim();
    parseList(twList, true);
    parseList(usList, false);
    xTaskCreatePinnedToCore(stockTask, "stocks", 12288, nullptr, 1, nullptr, 0);
}

int stocksSnapshot(Quote* out, int maxCount) {
    xSemaphoreTake(g_lock, portMAX_DELAY);
    int n = min(g_count, maxCount);
    memcpy(out, g_quotes, sizeof(Quote) * n);
    xSemaphoreGive(g_lock);
    return n;
}
