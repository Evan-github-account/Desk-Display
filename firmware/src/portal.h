#pragma once
#include <Arduino.h>

// Settings stored in NVS ("desk" namespace).
struct Settings {
    String ssid, pass;      // Wi-Fi
    String key;             // Finnhub API key
    String tw, us;          // symbol lists
};

void settingsLoad(Settings& s);

// Setup portal / settings web page.
//   AP mode : open AP "DeskDisplay-Setup", captive DNS, page at http://192.168.4.1
//   STA mode: same page on the LAN at http://deskdisplay.local (or the device IP)
// Saving reboots the device.
void portalBeginAP();
void portalBeginSTA();
void portalLoop();
bool portalIsAP();

constexpr const char* AP_SSID = "DeskDisplay-Setup";
constexpr const char* MDNS_NAME = "deskdisplay";
