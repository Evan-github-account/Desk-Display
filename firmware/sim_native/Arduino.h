// Minimal Arduino shim for the native (PC) UI preview.
#pragma once
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#include <algorithm>
#include <string>

struct String : std::string {  // only declared in headers, never used by ui.cpp
    using std::string::string;
};

#define PROGMEM
#define pgm_read_byte(addr) (*(const uint8_t*)(addr))

using std::max;
using std::min;

template <class T, class L, class H>
inline T constrain(T x, L lo, H hi) { return x < lo ? lo : (x > hi ? hi : x); }

struct SerialShim {
    void println(const char* s) { puts(s); }
    template <class... A> void printf(const char* f, A... a) { ::printf(f, a...); }
};
extern SerialShim Serial;

// The preview renders Taipei time (UTC+8) regardless of the PC's time zone.
inline struct tm* sim_localtime_r(const time_t* t, struct tm* out) {
    time_t l = *t + 8 * 3600;
    *out = *gmtime(&l);
    return out;
}
inline struct tm* sim_gmtime_r(const time_t* t, struct tm* out) {
    *out = *gmtime(t);
    return out;
}
#define localtime_r sim_localtime_r
#define gmtime_r sim_gmtime_r
