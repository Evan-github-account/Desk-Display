#pragma once
#include <Arduino.h>
#include <time.h>
#include "config.h"

struct Quote {
    char symbol[20];     // request id: "tse_2330" or "AAPL"
    char label[16];      // shown on screen
    bool tw;             // Taiwan market?
    bool valid;
    float price;
    float prevClose;
    float change;
    float pct;
    time_t updated;
    float hist[HIST_N];  // intraday prices, oldest first
    uint16_t histLen;
};

// Starts the background fetch task (core 0).
void stocksBegin(const String& twList, const String& usList, const String& finnhubKey);

// Copies the current quotes; returns how many.
int stocksSnapshot(Quote* out, int maxCount);

bool twMarketOpen(time_t now);
bool usMarketOpen(time_t now);
