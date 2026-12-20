// Native TFT_eSPI stand-in: primitives follow the Adafruit_GFX / TFT_eSPI algorithms,
// fonts are the library's own data (included from .pio/libdeps).
#include "TFT_eSPI.h"

#include <stdlib.h>

// font data straight from the TFT_eSPI library (paths are passed with -I by build.py)
#include "Fonts/glcdfont.c"
#include "Fonts/Font16.c"
#include "Fonts/Font32rle.c"
#include "Fonts/Font7srle.c"
#include "Fonts/Font64rle.c"
#include "Fonts/Font72rle.c"

static inline uint8_t font_glcd(uint16_t c, int i) { return font[c * 5 + i]; }

SerialShim Serial;

struct FontInfo {
    const unsigned char* const* chartbl;
    const unsigned char* widthtbl;
    uint8_t height, baseline;
};
static const FontInfo FONTS[9] = {
    {nullptr, nullptr, 0, 0},       {nullptr, nullptr, 8, 7},
    {chrtbl_f16, widtbl_f16, 16, 13}, {nullptr, nullptr, 0, 0},
    {chrtbl_f32, widtbl_f32, 26, 19}, {nullptr, nullptr, 0, 0},
    {chrtbl_f64, widtbl_f64, 48, 36}, {chrtbl_f7s, widtbl_f7s, 48, 47},
    {chrtbl_f72, widtbl_f72, 75, 73},
};

// ---------------------------------------------------------------- primitives
void TFT_eSPI::fillRect(int32_t x, int32_t y, int32_t w, int32_t h, uint32_t c) {
    if (w < 0) { x += w; w = -w; }
    if (h < 0) { y += h; h = -h; }
    for (int32_t j = y; j < y + h; j++)
        for (int32_t i = x; i < x + w; i++) drawPixel(i, j, c);
}

void TFT_eSPI::drawLine(int32_t x0, int32_t y0, int32_t x1, int32_t y1, uint32_t c) {
    bool steep = abs(y1 - y0) > abs(x1 - x0);
    if (steep) { std::swap(x0, y0); std::swap(x1, y1); }
    if (x0 > x1) { std::swap(x0, x1); std::swap(y0, y1); }
    int32_t dx = x1 - x0, dy = abs(y1 - y0), err = dx >> 1, ystep = (y0 < y1) ? 1 : -1;
    for (; x0 <= x1; x0++) {
        if (steep) drawPixel(y0, x0, c);
        else drawPixel(x0, y0, c);
        err -= dy;
        if (err < 0) { y0 += ystep; err += dx; }
    }
}

void TFT_eSPI::drawRect(int32_t x, int32_t y, int32_t w, int32_t h, uint32_t c) {
    drawFastHLine(x, y, w, c);
    drawFastHLine(x, y + h - 1, w, c);
    drawFastVLine(x, y, h, c);
    drawFastVLine(x + w - 1, y, h, c);
}

void TFT_eSPI::drawCircle(int32_t x0, int32_t y0, int32_t r, uint32_t c) {
    int32_t f = 1 - r, ddx = 1, ddy = -2 * r, x = 0, y = r;
    drawPixel(x0, y0 + r, c); drawPixel(x0, y0 - r, c);
    drawPixel(x0 + r, y0, c); drawPixel(x0 - r, y0, c);
    while (x < y) {
        if (f >= 0) { y--; ddy += 2; f += ddy; }
        x++; ddx += 2; f += ddx;
        drawPixel(x0 + x, y0 + y, c); drawPixel(x0 - x, y0 + y, c);
        drawPixel(x0 + x, y0 - y, c); drawPixel(x0 - x, y0 - y, c);
        drawPixel(x0 + y, y0 + x, c); drawPixel(x0 - y, y0 + x, c);
        drawPixel(x0 + y, y0 - x, c); drawPixel(x0 - y, y0 - x, c);
    }
}

void TFT_eSPI::circleHelper(int32_t x0, int32_t y0, int32_t r, uint8_t corner, uint32_t c) {
    int32_t f = 1 - r, ddx = 1, ddy = -2 * r, x = 0, y = r;
    while (x < y) {
        if (f >= 0) { y--; ddy += 2; f += ddy; }
        x++; ddx += 2; f += ddx;
        if (corner & 0x4) { drawPixel(x0 + x, y0 + y, c); drawPixel(x0 + y, y0 + x, c); }
        if (corner & 0x2) { drawPixel(x0 + x, y0 - y, c); drawPixel(x0 + y, y0 - x, c); }
        if (corner & 0x8) { drawPixel(x0 - y, y0 + x, c); drawPixel(x0 - x, y0 + y, c); }
        if (corner & 0x1) { drawPixel(x0 - y, y0 - x, c); drawPixel(x0 - x, y0 - y, c); }
    }
}

void TFT_eSPI::fillCircleHelper(int32_t x0, int32_t y0, int32_t r, uint8_t corner, int32_t delta, uint32_t c) {
    int32_t f = 1 - r, ddx = 1, ddy = -2 * r, x = 0, y = r;
    while (x < y) {
        if (f >= 0) { y--; ddy += 2; f += ddy; }
        x++; ddx += 2; f += ddx;
        if (corner & 0x1) { drawFastVLine(x0 + x, y0 - y, 2 * y + 1 + delta, c); drawFastVLine(x0 + y, y0 - x, 2 * x + 1 + delta, c); }
        if (corner & 0x2) { drawFastVLine(x0 - x, y0 - y, 2 * y + 1 + delta, c); drawFastVLine(x0 - y, y0 - x, 2 * x + 1 + delta, c); }
    }
}

void TFT_eSPI::fillCircle(int32_t x0, int32_t y0, int32_t r, uint32_t c) {
    drawFastVLine(x0, y0 - r, 2 * r + 1, c);
    fillCircleHelper(x0, y0, r, 3, 0, c);
}

void TFT_eSPI::drawRoundRect(int32_t x, int32_t y, int32_t w, int32_t h, int32_t r, uint32_t c) {
    drawFastHLine(x + r, y, w - 2 * r, c);
    drawFastHLine(x + r, y + h - 1, w - 2 * r, c);
    drawFastVLine(x, y + r, h - 2 * r, c);
    drawFastVLine(x + w - 1, y + r, h - 2 * r, c);
    circleHelper(x + r, y + r, r, 1, c);
    circleHelper(x + w - r - 1, y + r, r, 2, c);
    circleHelper(x + w - r - 1, y + h - r - 1, r, 4, c);
    circleHelper(x + r, y + h - r - 1, r, 8, c);
}

void TFT_eSPI::fillRoundRect(int32_t x, int32_t y, int32_t w, int32_t h, int32_t r, uint32_t c) {
    fillRect(x + r, y, w - 2 * r, h, c);
    fillCircleHelper(x + w - r - 1, y + r, r, 1, h - 2 * r - 1, c);
    fillCircleHelper(x + r, y + r, r, 2, h - 2 * r - 1, c);
}

void TFT_eSPI::fillTriangle(int32_t x0, int32_t y0, int32_t x1, int32_t y1, int32_t x2, int32_t y2, uint32_t c) {
    if (y0 > y1) { std::swap(y0, y1); std::swap(x0, x1); }
    if (y1 > y2) { std::swap(y2, y1); std::swap(x2, x1); }
    if (y0 > y1) { std::swap(y0, y1); std::swap(x0, x1); }
    for (int32_t y = y0; y <= y2; y++) {
        auto edge = [](int32_t ya, int32_t xa, int32_t yb, int32_t xb, int32_t yy) {
            return yb == ya ? xa : xa + (xb - xa) * (yy - ya) / (yb - ya);
        };
        int32_t a = edge(y0, x0, y2, x2, y);
        int32_t b = y < y1 ? edge(y0, x0, y1, x1, y) : edge(y1, x1, y2, x2, y);
        if (a > b) std::swap(a, b);
        drawFastHLine(a, y, b - a + 1, c);
    }
}

// ---------------------------------------------------------------- text
int16_t TFT_eSPI::fontHeight(uint8_t font) { return font == 1 ? 8 : FONTS[font].height; }

int16_t TFT_eSPI::textWidth(const char* s, uint8_t font) {
    int16_t w = 0;
    if (font == 1) return 6 * (int16_t)strlen(s);
    for (; *s; s++) {
        uint8_t ch = (uint8_t)*s;
        w += FONTS[font].widthtbl[(ch > 31 && ch < 128) ? ch - 32 : 0];
    }
    return w;
}

int16_t TFT_eSPI::drawChar(uint16_t uni, int32_t x, int32_t y, uint8_t font) {
    if (font == 1) {  // classic 5x7 GLCD
        for (int8_t i = 0; i < 6; i++) {
            uint8_t line = i == 5 ? 0 : font_glcd(uni, i);
            for (int8_t j = 0; j < 8; j++, line >>= 1) {
                if (line & 1) drawPixel(x + i, y + j, textcolor);
                else if (textbgcolor != textcolor) drawPixel(x + i, y + j, textbgcolor);
            }
        }
        return 6;
    }
    if (uni < 32 || uni > 127) return 0;
    uni -= 32;
    const FontInfo& fi = FONTS[font];
    const uint8_t* p = fi.chartbl[uni];
    int32_t width = fi.widthtbl[uni], height = fi.height;
    if (font == 2) {  // 1 bpp bitmap rows
        int32_t w = (width + 6) / 8;
        for (int32_t i = 0; i < height; i++)
            for (int32_t k = 0; k < w; k++) {
                uint8_t line = p[w * i + k];
                for (int b = 0; b < 8; b++)
                    if (line & (0x80 >> b)) drawPixel(x + k * 8 + b, y + i, textcolor);
            }
        return width;
    }
    // RLE: bit7 set = run of (n&0x7F)+1 ink pixels, else n+1 background pixels
    int32_t total = width * height, pc = 0;
    while (pc < total) {
        uint8_t n = *p++;
        bool ink = n & 0x80;
        int32_t run = (n & 0x7F) + 1;
        while (run--) {
            if (ink) drawPixel(x + pc % width, y + pc / width, textcolor);
            else if (textbgcolor != textcolor) drawPixel(x + pc % width, y + pc / width, textbgcolor);
            pc++;
        }
    }
    return width;
}

int16_t TFT_eSPI::drawString(const char* s, int32_t x, int32_t y, uint8_t font) {
    int16_t cw = textWidth(s, font), ch = fontHeight(font);
    switch (textdatum) {
        case TC_DATUM: x -= cw / 2; break;
        case TR_DATUM: x -= cw; break;
        case ML_DATUM: y -= ch / 2; break;
        case MC_DATUM: x -= cw / 2; y -= ch / 2; break;
        case MR_DATUM: x -= cw; y -= ch / 2; break;
        case BL_DATUM: y -= ch; break;
        case BC_DATUM: x -= cw / 2; y -= ch; break;
        case BR_DATUM: x -= cw; y -= ch; break;
    }
    int16_t sum = 0;
    for (; *s; s++) sum += drawChar((uint8_t)*s, x + sum, y, font);
    return sum;
}

bool TFT_eSPI::savePPM(const char* path) const {
    FILE* f = fopen(path, "wb");
    if (!f) return false;
    fprintf(f, "P6\n%d %d\n255\n", _w, _h);
    for (uint16_t c : fb) {
        uint8_t rgb[3] = {(uint8_t)(((c >> 11) & 0x1F) * 255 / 31), (uint8_t)(((c >> 5) & 0x3F) * 255 / 63),
                          (uint8_t)((c & 0x1F) * 255 / 31)};
        fwrite(rgb, 1, 3, f);
    }
    fclose(f);
    return true;
}
