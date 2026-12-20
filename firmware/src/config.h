#pragma once
#include <Arduino.h>

#ifndef SIMULATION
#define SIMULATION 0
#endif
#ifndef SIM_FINNHUB_KEY
#define SIM_FINNHUB_KEY ""
#endif

// ---------------- Pins (must match hardware/gen/design.py) ----------------
constexpr int PIN_BL = 7;        // backlight PWM (high = on)
constexpr int PIN_I2C_SDA = 4;
constexpr int PIN_I2C_SCL = 5;
constexpr int PIN_LDR = 6;       // ambient light, ADC1
constexpr int PIN_LED = 2;       // status LED
constexpr int PIN_BOOT = 0;      // hold at power-up: re-calibrate touch + open setup portal

// ---------------- Display ----------------
constexpr uint8_t SCREEN_ROTATION = 1;   // 1 or 3 (landscape); flip if upside down

// ---------------- Time ----------------
constexpr const char* TZ_INFO = "CST-8";  // Asia/Taipei
constexpr const char* NTP1 = "tw.pool.ntp.org";
constexpr const char* NTP2 = "pool.ntp.org";
constexpr const char* NTP3 = "time.google.com";

// ---------------- Stocks (defaults; editable in the Wi-Fi setup portal) ----------------
// TW: "<ex>_<code>:<label>", ex = tse (listed) or otc. t00 = TAIEX, o00 = OTC index.
// Labels are ASCII because the built-in fonts have no CJK glyphs.
constexpr const char* DEFAULT_TW_SYMBOLS = "tse_t00:TAIEX,tse_2330:TSMC,tse_2317:HonHai,tse_0050:0050";
// US: Finnhub symbols (free tier has no indices: use ETFs such as SPY / QQQ).
constexpr const char* DEFAULT_US_SYMBOLS = "SPY,QQQ,AAPL,NVDA,TSM";

// Taiwan convention: red = up. US convention: green = up.
constexpr bool TW_RED_UP = true;
constexpr bool US_RED_UP = false;

constexpr uint32_t TW_REFRESH_OPEN_MS   = 15 * 1000;       // TWSE blocks >3 req / 5 s
constexpr uint32_t US_REFRESH_OPEN_MS   = 60 * 1000;       // Finnhub free: 60 calls / min
constexpr uint32_t REFRESH_CLOSED_MS    = 15 * 60 * 1000;
constexpr uint32_t MARKET_PAGE_MS       = 10 * 1000;  // per watchlist screen on a market page
constexpr uint32_t CLOCK_PAGE_MS        = 15 * 1000;  // clock page duration in auto cycle
constexpr bool AUTO_PAGE_CYCLE          = true;       // false = pages change only by touch

// ---------------- Sensor ----------------
// The board self-heats a little even on the isolated tongue: calibrate against a
// reference thermometer after 30 min of running and put the difference here.
constexpr float TEMP_OFFSET_C = 0.0f;
constexpr float HUM_OFFSET_PCT = 0.0f;
constexpr uint32_t SENSOR_PERIOD_MS = 5000;

constexpr int MAX_QUOTES = 12;
constexpr int HIST_N = 120;       // intraday sparkline samples per symbol
