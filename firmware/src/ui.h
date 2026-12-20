#pragma once
#include <TFT_eSPI.h>
#include "stocks.h"

enum Page : uint8_t { PAGE_CLOCK, PAGE_TW, PAGE_US, PAGE_COUNT };

struct UiState {
    Page page;
    time_t now;
    bool timeValid;
    float tempC, humPct;
    bool sensorOk;
    int rssi;              // 0 = disconnected
    const Quote* quotes;
    int quoteCount;
    int listPage;          // market page: which screenful of the watchlist
    const char* brightnessLabel;
};

// Touch zones (screen coordinates, landscape 320 x 240)
constexpr int UI_HEADER_H = 34;    // market page: tap the header (time) -> back to the clock page
constexpr int UI_LIST_ROWS = 5;    // watchlist rows per screen

// Market page = first symbol of that market (index / headline) + the rest as a watchlist.
// Returns how many symbols the market has, and how many watchlist screens it needs.
inline int uiMarketCount(const Quote* q, int n, bool tw) {
    int c = 0;
    for (int i = 0; i < n; i++) c += q[i].tw == tw;
    return c;
}
inline int uiListPages(const Quote* q, int n, bool tw) {
    int w = uiMarketCount(q, n, tw) - 1;
    return w <= 0 ? 1 : (w + UI_LIST_ROWS - 1) / UI_LIST_ROWS;
}

void uiBegin(TFT_eSPI& tft);
void uiDraw(const UiState& s);
void uiMessage(const char* title, const char* line1, const char* line2 = nullptr);
