// Native stand-in for TFT_eSPI: draws into an RGB565 framebuffer using the
// library's own font data, so text looks exactly like on the device.
// Only the API used by src/ui.cpp is implemented.
#pragma once
#include <vector>

#include "Arduino.h"

#define TL_DATUM 0
#define TC_DATUM 1
#define TR_DATUM 2
#define ML_DATUM 3
#define MC_DATUM 4
#define MR_DATUM 5
#define BL_DATUM 6
#define BC_DATUM 7
#define BR_DATUM 8

#define TFT_BLACK 0x0000
#define TFT_WHITE 0xFFFF

class TFT_eSPI {
public:
    TFT_eSPI(int16_t w = 320, int16_t h = 240) : _w(w), _h(h), fb(w * h, 0) {}
    virtual ~TFT_eSPI() {}

    int16_t width() const { return _w; }
    int16_t height() const { return _h; }
    uint16_t color565(uint8_t r, uint8_t g, uint8_t b) { return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3); }

    virtual void drawPixel(int32_t x, int32_t y, uint32_t c) {
        if (x >= 0 && y >= 0 && x < _w && y < _h) fb[y * _w + x] = (uint16_t)c;
    }
    void fillRect(int32_t x, int32_t y, int32_t w, int32_t h, uint32_t c);
    void fillScreen(uint32_t c) { fillRect(0, 0, _w, _h, c); }
    void drawFastHLine(int32_t x, int32_t y, int32_t w, uint32_t c) { fillRect(x, y, w, 1, c); }
    void drawFastVLine(int32_t x, int32_t y, int32_t h, uint32_t c) { fillRect(x, y, 1, h, c); }
    void drawLine(int32_t x0, int32_t y0, int32_t x1, int32_t y1, uint32_t c);
    void drawRect(int32_t x, int32_t y, int32_t w, int32_t h, uint32_t c);
    void drawCircle(int32_t x0, int32_t y0, int32_t r, uint32_t c);
    void fillCircle(int32_t x0, int32_t y0, int32_t r, uint32_t c);
    void drawRoundRect(int32_t x, int32_t y, int32_t w, int32_t h, int32_t r, uint32_t c);
    void fillRoundRect(int32_t x, int32_t y, int32_t w, int32_t h, int32_t r, uint32_t c);
    void fillTriangle(int32_t x0, int32_t y0, int32_t x1, int32_t y1, int32_t x2, int32_t y2, uint32_t c);

    void setTextColor(uint16_t c) { textcolor = textbgcolor = c; }
    void setTextColor(uint16_t c, uint16_t bg) { textcolor = c; textbgcolor = bg; }
    void setTextDatum(uint8_t d) { textdatum = d; }
    int16_t textWidth(const char* s, uint8_t font);
    int16_t fontHeight(uint8_t font);
    int16_t drawString(const char* s, int32_t x, int32_t y, uint8_t font);
    int16_t drawChar(uint16_t c, int32_t x, int32_t y, uint8_t font);

    // export
    bool savePPM(const char* path) const;

    std::vector<uint16_t> fb;

protected:
    int16_t _w, _h;
    uint16_t textcolor = 0xFFFF, textbgcolor = 0xFFFF;
    uint8_t textdatum = TL_DATUM;

    void circleHelper(int32_t x0, int32_t y0, int32_t r, uint8_t corner, uint32_t c);
    void fillCircleHelper(int32_t x0, int32_t y0, int32_t r, uint8_t corner, int32_t delta, uint32_t c);
};

class TFT_eSprite : public TFT_eSPI {
public:
    explicit TFT_eSprite(TFT_eSPI* parent) : TFT_eSPI(0, 0), _parent(parent) {}
    void setColorDepth(int) {}
    void* createSprite(int16_t w, int16_t h) {
        _w = w;
        _h = h;
        fb.assign(w * h, 0);
        return fb.data();
    }
    void fillSprite(uint32_t c) { fillScreen(c); }
    void pushSprite(int32_t x, int32_t y) {
        for (int j = 0; j < _h; j++)
            for (int i = 0; i < _w; i++) _parent->drawPixel(x + i, y + j, fb[j * _w + i]);
    }

private:
    TFT_eSPI* _parent;
};
