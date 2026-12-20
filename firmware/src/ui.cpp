#include "ui.h"

#include <math.h>
#include <string.h>

static TFT_eSPI* g_tft;
static TFT_eSprite* g_spr;
static bool g_useSprite = false;

// Palette (dark theme, inspired by SenseCAP Indicator)
static uint16_t C_BG, C_CARD, C_CARD2, C_TEXT, C_DIM, C_ACCENT, C_UP_RED, C_UP_GREEN, C_TEMP, C_HUM;

static uint16_t rgb(uint8_t r, uint8_t g, uint8_t b) { return g_tft->color565(r, g, b); }

void uiBegin(TFT_eSPI& tft) {
    g_tft = &tft;
    C_BG = rgb(10, 12, 18);
    C_CARD = rgb(26, 30, 42);
    C_CARD2 = rgb(36, 42, 58);
    C_TEXT = rgb(235, 238, 245);
    C_DIM = rgb(130, 138, 156);
    C_ACCENT = rgb(0, 190, 160);
    C_UP_RED = rgb(240, 70, 70);
    C_UP_GREEN = rgb(40, 200, 110);
    C_TEMP = rgb(255, 150, 60);
    C_HUM = rgb(70, 160, 255);

    g_spr = new TFT_eSprite(&tft);
    g_spr->setColorDepth(16);
    g_useSprite = g_spr->createSprite(tft.width(), tft.height()) != nullptr;  // ~150 KB, PSRAM
    if (!g_useSprite) Serial.println("[ui] sprite alloc failed, drawing direct (flicker)");
}

// TFT_eSprite derives from TFT_eSPI, so all drawing goes through this pointer.
static TFT_eSPI& gfx() { return g_useSprite ? *(TFT_eSPI*)g_spr : *g_tft; }

static void present() {
    if (g_useSprite) g_spr->pushSprite(0, 0);
}

static const char* WD[] = {"SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"};

// ---------------------------------------------------------------- widgets
static void wifiIcon(TFT_eSPI& d, int x, int y, int rssi) {
    int bars = rssi == 0 ? 0 : rssi > -55 ? 4 : rssi > -65 ? 3 : rssi > -75 ? 2 : 1;
    for (int i = 0; i < 4; i++) {
        int h = 4 + i * 3;
        d.fillRect(x + i * 5, y + 13 - h, 3, h, i < bars ? C_TEXT : C_CARD2);
    }
    if (rssi == 0) d.drawLine(x, y, x + 18, y + 13, C_UP_RED);
}

static void degree(TFT_eSPI& d, int x, int y, int r, uint16_t c) {
    d.drawCircle(x, y, r, c);
    d.drawCircle(x, y, r - 1, c);
}

static void thermometer(TFT_eSPI& d, int x, int y, uint16_t bg) {
    d.fillRoundRect(x + 3, y, 6, 18, 3, C_TEMP);
    d.fillCircle(x + 6, y + 20, 6, C_TEMP);
    d.fillRect(x + 5, y + 3, 2, 12, bg);
}

static void droplet(TFT_eSPI& d, int x, int y) {
    d.fillCircle(x + 6, y + 17, 7, C_HUM);
    d.fillTriangle(x + 6, y, x - 1, y + 15, x + 13, y + 15, C_HUM);
}

static void marketBadge(TFT_eSPI& d, int x, int y, const char* txt, bool open) {
    d.fillRoundRect(x, y, 34, 14, 7, open ? C_ACCENT : C_CARD2);
    d.setTextColor(open ? C_BG : C_DIM);
    d.setTextDatum(MC_DATUM);
    d.drawString(txt, x + 17, y + 7, 1);
}

// Right part of every header: [brightness] [TW] [US] [wifi]
static void headerRight(TFT_eSPI& d, const UiState& s, int y) {
    const int W = g_tft->width();
    if (s.brightnessLabel && strcmp(s.brightnessLabel, "AUTO") != 0) {  // only shown when overridden
        d.setTextDatum(MR_DATUM);
        d.setTextColor(C_DIM);
        d.drawString(s.brightnessLabel, W - 114, y + 7, 1);
    }
    marketBadge(d, W - 108, y, "TW", s.timeValid && twMarketOpen(s.now));
    marketBadge(d, W - 70, y, "US", s.timeValid && usMarketOpen(s.now));
    wifiIcon(d, W - 28, y, s.rssi);
}

static void pageDots(TFT_eSPI& d, int cx, int y, int n, int active) {
    int x0 = cx - (n * 10 - 4) / 2;
    for (int i = 0; i < n; i++) d.fillCircle(x0 + i * 10 + 3, y, 3, i == active ? C_ACCENT : C_CARD2);
}

static void formatPrice(char* buf, size_t n, float v) {
    char raw[24];
    snprintf(raw, sizeof(raw), "%.2f", v);           // e.g. 23312.87
    char* dot = strchr(raw, '.');
    int intLen = dot ? (int)(dot - raw) : (int)strlen(raw);
    size_t o = 0;
    for (int i = 0; raw[i] && o + 1 < n; i++) {      // 23,312.87
        if (i > 0 && i < intLen && (intLen - i) % 3 == 0 && raw[0] != '-') buf[o++] = ',';
        buf[o++] = raw[i];
    }
    buf[o] = 0;
}

static void arrow(TFT_eSPI& d, int x, int y, bool up, uint16_t c) {   // 12 x 9 triangle
    if (up) d.fillTriangle(x, y + 9, x + 12, y + 9, x + 6, y, c);
    else d.fillTriangle(x, y, x + 12, y, x + 6, y + 9, c);
}

static void sparkline(TFT_eSPI& d, const Quote& q, int x, int y, int w, int h, uint16_t col) {
    d.drawRoundRect(x, y, w, h, 8, C_CARD2);
    if (q.histLen < 2) {
        d.setTextColor(C_DIM);
        d.setTextDatum(MC_DATUM);
        d.drawString("market closed", x + w / 2, y + h / 2, 2);
        return;
    }
    float lo = q.prevClose, hi = q.prevClose;
    for (int i = 0; i < q.histLen; i++) {
        lo = fminf(lo, q.hist[i]);
        hi = fmaxf(hi, q.hist[i]);
    }
    if (hi - lo < 1e-6f) hi = lo + 1;
    auto py = [&](float v) { return y + h - 6 - (int)((v - lo) / (hi - lo) * (h - 12)); };
    int base = py(q.prevClose);
    for (int xx = x + 6; xx < x + w - 6; xx += 6) d.drawFastHLine(xx, base, 3, C_DIM);  // prev close
    int n = q.histLen;
    for (int i = 1; i < n; i++) {
        int x0 = x + 6 + (i - 1) * (w - 12) / (n - 1);
        int x1 = x + 6 + i * (w - 12) / (n - 1);
        d.drawLine(x0, py(q.hist[i - 1]), x1, py(q.hist[i]), col);
        d.drawLine(x0, py(q.hist[i - 1]) + 1, x1, py(q.hist[i]) + 1, col);
    }
}

// ---------------------------------------------------------------- clock page
static void drawClockPage(TFT_eSPI& d, const UiState& s, const struct tm& t) {
    const int W = g_tft->width();
    char buf[40];

    // header: date + status
    d.setTextDatum(TL_DATUM);
    d.setTextColor(C_DIM);
    if (s.timeValid) snprintf(buf, sizeof(buf), "%04d-%02d-%02d  %s", t.tm_year + 1900, t.tm_mon + 1, t.tm_mday, WD[t.tm_wday]);
    else snprintf(buf, sizeof(buf), "syncing time...");
    d.drawString(buf, 8, 5, 2);
    headerRight(d, s, 5);

    // big clock, vertically centred in the upper area
    d.setTextDatum(TL_DATUM);              // headerRight() leaves MC/MR datum behind
    d.setTextColor(C_TEXT);
    if (s.timeValid) snprintf(buf, sizeof(buf), "%02d:%02d", t.tm_hour, t.tm_min);
    else snprintf(buf, sizeof(buf), "--:--");
    int cw = d.textWidth(buf, 8);
    int cx = (W - cw - 34) / 2;
    d.drawString(buf, cx, 38, 8);
    if (s.timeValid) {
        d.setTextColor(C_ACCENT);
        snprintf(buf, sizeof(buf), "%02d", t.tm_sec);
        d.drawString(buf, cx + cw + 6, 84, 4);
    }

    // environment cards
    const int ey = 136, eh = 70, ew = (W - 20) / 2;
    for (int i = 0; i < 2; i++) d.fillRoundRect(6 + i * (ew + 8), ey, ew, eh, 12, C_CARD);
    d.setTextDatum(TL_DATUM);
    d.setTextColor(C_DIM);
    d.drawString("TEMPERATURE", 16, ey + 8, 1);
    d.drawString("HUMIDITY", 24 + ew, ey + 8, 1);
    thermometer(d, 16, ey + 28, C_CARD);
    droplet(d, 24 + ew, ey + 30);
    d.setTextColor(C_TEXT);
    if (s.sensorOk) {
        snprintf(buf, sizeof(buf), "%.1f", s.tempC);
        d.drawString(buf, 32, ey + 22, 6);
        int tw = d.textWidth(buf, 6);
        degree(d, 40 + tw, ey + 28, 3, C_TEXT);
        d.drawString("C", 45 + tw, ey + 24, 2);
        snprintf(buf, sizeof(buf), "%.0f", s.humPct);
        d.drawString(buf, 46 + ew, ey + 22, 6);
        d.drawString("%", 50 + ew + d.textWidth(buf, 6), ey + 24, 4);
    } else {
        d.setTextColor(C_DIM);
        d.drawString("sensor?", 40, ey + 34, 2);
        d.drawString("sensor?", 48 + ew, ey + 34, 2);
    }

    pageDots(d, W / 2, 226, PAGE_COUNT, 0);
}

// ---------------------------------------------------------------- market pages
static uint16_t quoteColor(const Quote& q) {
    bool redUp = q.tw ? TW_RED_UP : US_RED_UP;
    uint16_t up = redUp ? C_UP_RED : C_UP_GREEN, down = redUp ? C_UP_GREEN : C_UP_RED;
    return !q.valid || q.change == 0 ? C_TEXT : (q.change > 0 ? up : down);
}

// Small header used by the market pages: time on the left (tap = back to clock).
static void marketHeader(TFT_eSPI& d, const UiState& s, const struct tm& t, const char* title) {
    const int W = g_tft->width();
    char buf[24];
    d.setTextDatum(TL_DATUM);
    d.setTextColor(C_TEXT);
    if (s.timeValid) snprintf(buf, sizeof(buf), "%02d:%02d", t.tm_hour, t.tm_min);
    else snprintf(buf, sizeof(buf), "--:--");
    d.drawString(buf, 8, 4, 4);
    int x = 8 + d.textWidth(buf, 4) + 3;
    if (s.timeValid) {
        d.setTextColor(C_ACCENT);
        snprintf(buf, sizeof(buf), "%02d", t.tm_sec);
        d.drawString(buf, x, 12, 2);
        x += 24;
    }
    d.setTextColor(C_DIM);
    d.drawString(title, x, 12, 2);
    headerRight(d, s, 9);
    d.drawFastHLine(8, UI_HEADER_H - 2, W - 16, C_CARD2);
}

static void headlineCard(TFT_eSPI& d, const Quote& q, int x, int y, int w, int h) {
    char buf[32];
    uint16_t col = quoteColor(q);
    d.fillRoundRect(x, y, w, h, 12, C_CARD);
    d.setTextDatum(TL_DATUM);
    d.setTextColor(C_DIM);
    d.drawString(q.label, x + 10, y + 6, 2);
    if (q.valid) {
        formatPrice(buf, sizeof(buf), q.price);
        d.setTextColor(col);
        d.drawString(buf, x + 10, y + 24, 4);
        int cx = x + 10;
        if (q.change != 0) {
            arrow(d, cx, y + h - 17, q.change > 0, col);
            cx += 16;
        }
        snprintf(buf, sizeof(buf), "%+.2f  %+.2f%%", q.change, q.pct);
        d.drawString(buf, cx, y + h - 20, 2);
    } else {
        d.setTextColor(C_DIM);
        d.drawString(q.tw ? "loading..." : "need Finnhub key", x + 10, y + 30, 2);
    }
    const int sw = w * 46 / 100;
    sparkline(d, q, x + w - sw - 6, y + 6, sw, h - 12, col);
}

static void watchRow(TFT_eSPI& d, const Quote& q, int y, int h) {
    const int W = g_tft->width();
    char buf[32];
    uint16_t col = quoteColor(q);
    d.setTextDatum(ML_DATUM);
    d.setTextColor(C_TEXT);
    d.drawString(q.label, 14, y + h / 2, 2);
    if (!q.valid) {
        d.setTextDatum(MR_DATUM);
        d.setTextColor(C_DIM);
        d.drawString(q.tw ? "loading..." : "no key", W - 14, y + h / 2, 2);
        return;
    }
    formatPrice(buf, sizeof(buf), q.price);
    d.setTextDatum(MR_DATUM);
    d.drawString(buf, W - 96, y + h / 2, 2);
    // change % pill
    const int pw = 72, px = W - 12 - pw;
    uint16_t pill = q.change == 0 ? C_CARD2 : col;
    d.fillRoundRect(px, y + 2, pw, h - 4, 5, pill);
    d.setTextDatum(MC_DATUM);
    d.setTextColor(q.change == 0 ? C_TEXT : C_BG);
    snprintf(buf, sizeof(buf), "%+.2f%%", q.pct);
    d.drawString(buf, px + pw / 2, y + h / 2, 2);
}

static void drawMarketPage(TFT_eSPI& d, const UiState& s, const struct tm& t, bool tw) {
    const int W = g_tft->width(), H = g_tft->height();
    marketHeader(d, s, t, tw ? "TAIWAN" : "UNITED STATES");

    // collect this market's quotes
    const Quote* mq[MAX_QUOTES];
    int n = 0;
    for (int i = 0; i < s.quoteCount && n < MAX_QUOTES; i++)
        if (s.quotes[i].tw == tw) mq[n++] = &s.quotes[i];
    if (n == 0) {
        d.setTextDatum(MC_DATUM);
        d.setTextColor(C_DIM);
        d.drawString("no symbols - add them at", W / 2, H / 2 - 10, 2);
        d.drawString("http://deskdisplay.local", W / 2, H / 2 + 10, 2);
        return;
    }

    // headline (index) = first symbol
    const int hy = UI_HEADER_H + 4, hh = 70;
    headlineCard(d, *mq[0], 6, hy, W - 12, hh);

    // watchlist
    const int ly = hy + hh + 6, rh = 22;
    int wl = n - 1;
    if (wl == 0) {
        d.setTextDatum(MC_DATUM);
        d.setTextColor(C_DIM);
        d.drawString("watchlist empty", W / 2, ly + 50, 2);
    }
    int pages = wl <= 0 ? 1 : (wl + UI_LIST_ROWS - 1) / UI_LIST_ROWS;
    int pg = s.listPage % pages;
    for (int r = 0; r < UI_LIST_ROWS; r++) {
        int i = 1 + pg * UI_LIST_ROWS + r;
        if (i >= n) break;
        int y = ly + r * rh;
        if (r > 0) d.drawFastHLine(14, y, W - 28, C_CARD);
        watchRow(d, *mq[i], y, rh);
    }

    // footer: environment + list page dots
    d.setTextDatum(BL_DATUM);
    d.setTextColor(C_DIM);
    char buf[24];
    if (s.sensorOk) {
        int fx = 12;
        snprintf(buf, sizeof(buf), "%.1f", s.tempC);
        fx += d.drawString(buf, fx, H - 1, 1);
        degree(d, fx + 2, H - 8, 1, C_DIM);
        snprintf(buf, sizeof(buf), "C  %.0f %%", s.humPct);
        d.drawString(buf, fx + 5, H - 1, 1);
    }
    if (pages > 1) pageDots(d, W / 2, H - 5, pages, pg);
}

// ---------------------------------------------------------------- entry points
void uiDraw(const UiState& s) {
    TFT_eSPI& d = gfx();
    d.fillScreen(C_BG);
    struct tm t = {};
    if (s.timeValid) localtime_r(&s.now, &t);
    if (s.page == PAGE_TW) drawMarketPage(d, s, t, true);
    else if (s.page == PAGE_US) drawMarketPage(d, s, t, false);
    else drawClockPage(d, s, t);
    present();
}

void uiMessage(const char* title, const char* line1, const char* line2) {
    TFT_eSPI& d = gfx();
    const int W = g_tft->width(), H = g_tft->height();
    d.fillScreen(C_BG);
    d.fillRoundRect(16, 40, W - 32, H - 80, 14, C_CARD);
    d.setTextDatum(MC_DATUM);
    d.setTextColor(C_ACCENT);
    d.drawString(title, W / 2, 75, 4);
    d.setTextColor(C_TEXT);
    d.drawString(line1, W / 2, 120, 2);
    if (line2) d.drawString(line2, W / 2, 145, 2);
    present();
}
