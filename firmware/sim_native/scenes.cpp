// Renders the real src/ui.cpp into PPM images for a set of scenarios.
#include <math.h>
#include <stdlib.h>

#include <string>

#include "../src/stocks.h"
#include "../src/ui.h"

// ---- stand-ins for stocks.cpp (market state comes from the scenario) ----
static bool g_twOpen = false, g_usOpen = false;
bool twMarketOpen(time_t) { return g_twOpen; }
bool usMarketOpen(time_t) { return g_usOpen; }

static time_t taipei(int y, int mo, int d, int h, int mi, int s) {  // Taipei local -> UTC epoch
    y -= mo <= 2;                                                       // days from civil (H. Hinnant)
    long era = y / 400, yoe = y - era * 400;
    long doy = (153 * (mo + (mo > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    long days = era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
    return (time_t)(days * 86400 + h * 3600 + mi * 60 + s - 8 * 3600);
}

static Quote makeQuote(const char* sym, const char* label, bool tw, float prev, float last, int n, unsigned seed) {
    Quote q = {};
    snprintf(q.symbol, sizeof(q.symbol), "%s", sym);
    snprintf(q.label, sizeof(q.label), "%s", label);
    q.tw = tw;
    q.prevClose = prev;
    srand(seed);
    float walk = 0, vol = prev * 0.0012f;          // smoothed random walk that ends at `last`
    for (int i = 0; i < n && i < HIST_N; i++) {
        walk = walk * 0.9f + (rand() % 1000 - 500) / 500.0f * vol;
        float drift = prev + (last - prev) * (i + 1) / n;
        float fade = 1.0f - (float)(i + 1) / n;
        q.hist[q.histLen++] = drift + walk * 3.0f * fade;
    }
    if (n) q.hist[q.histLen - 1] = last;
    q.price = last;
    q.change = last - prev;
    q.pct = q.change / prev * 100.0f;
    q.valid = true;
    return q;
}

static int g_n = 0;
static void shot(TFT_eSPI& tft, const char* name) {
    std::string p = std::string("out/") + name + ".ppm";
    tft.savePPM(p.c_str());
    printf("%s\n", p.c_str());
    g_n++;
}

int main() {
    TFT_eSPI tft(320, 240);
    uiBegin(tft);

    Quote q[12];
    int n = 0;
    q[n++] = makeQuote("tse_t00", "TAIEX", true, 23105.42f, 23312.87f, 90, 1);
    q[n++] = makeQuote("tse_2330", "TSMC", true, 1085.0f, 1070.0f, 90, 2);
    q[n++] = makeQuote("tse_2317", "HonHai", true, 212.5f, 212.5f, 90, 3);
    q[n++] = makeQuote("tse_0050", "0050", true, 196.35f, 198.10f, 90, 4);
    q[n++] = makeQuote("tse_2454", "MediaTek", true, 1385.0f, 1410.0f, 90, 5);
    q[n++] = makeQuote("tse_2308", "Delta", true, 402.0f, 398.5f, 90, 6);
    q[n++] = makeQuote("tse_2881", "Fubon", true, 88.4f, 89.1f, 90, 7);
    q[n++] = makeQuote("SPY", "SPY", false, 602.31f, 607.95f, 80, 8);
    q[n++] = makeQuote("QQQ", "QQQ", false, 521.10f, 526.44f, 80, 9);
    q[n++] = makeQuote("NVDA", "NVDA", false, 141.2f, 137.66f, 80, 10);
    q[n++] = makeQuote("TSM", "TSM", false, 198.3f, 201.92f, 80, 11);
    q[n] = makeQuote("AAPL", "AAPL", false, 251.04f, 0, 0, 12);
    q[n++].valid = false;

    UiState s = {};
    s.timeValid = true;
    s.tempC = 24.6f;
    s.humPct = 57.0f;
    s.sensorOk = true;
    s.rssi = -58;
    s.quotes = q;
    s.quoteCount = n;
    s.brightnessLabel = "AUTO";

    // 1: clock page
    g_twOpen = true; g_usOpen = false;
    s.now = taipei(2026, 12, 21, 10, 42, 17);
    s.page = PAGE_CLOCK; uiDraw(s); shot(tft, "p01_clock");

    // 2-3: TW page, watchlist screens 1 and 2
    s.page = PAGE_TW;
    s.listPage = 0; uiDraw(s); shot(tft, "p02_tw_list1");
    s.listPage = 1; uiDraw(s); shot(tft, "p03_tw_list2");

    // 4: US page at night (Taipei 23:15)
    g_twOpen = false; g_usOpen = true;
    s.now = taipei(2026, 12, 21, 23, 15, 3);
    s.page = PAGE_US; s.listPage = 0; uiDraw(s); shot(tft, "p04_us_open");

    // 5: both closed (history cleared), night brightness
    g_twOpen = g_usOpen = false;
    s.now = taipei(2026, 12, 20, 15, 5, 40);
    Quote closed[12];
    for (int i = 0; i < n; i++) { closed[i] = q[i]; closed[i].histLen = 0; }
    s.quotes = closed;
    s.page = PAGE_TW; s.brightnessLabel = "NIGHT"; uiDraw(s); shot(tft, "p05_tw_closed_night");
    s.quotes = q; s.brightnessLabel = "AUTO";

    // 6: US without a Finnhub key (nothing valid)
    Quote nokey[12];
    int m = 0;
    for (int i = 0; i < n; i++) if (!q[i].tw && m < 4) { nokey[m] = q[i]; nokey[m].valid = false; nokey[m].histLen = 0; m++; }
    UiState u = s; u.quotes = nokey; u.quoteCount = m; u.page = PAGE_US;
    uiDraw(u); shot(tft, "p06_us_no_key");

    // 7: booting / offline, clock page
    UiState b = s;
    b.page = PAGE_CLOCK; b.timeValid = false; b.sensorOk = false; b.rssi = 0; b.now = 0;
    uiDraw(b); shot(tft, "p07_clock_booting_offline");

    // 8: message screen
    uiMessage("Wi-Fi setup", "Join Wi-Fi \"DeskDisplay-Setup\"", "then open http://192.168.4.1"); shot(tft, "p08_wifi_setup");

    printf("%d scenes\n", g_n);
    return 0;
}
