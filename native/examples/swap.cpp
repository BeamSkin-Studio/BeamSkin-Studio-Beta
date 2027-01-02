#include "../addon_host/photoshop.h"
#include <cstring>
extern "C" __declspec(dllexport) void PluginMain(short selector, FilterRecord* r, intptr_t* data, short* result) {
    *result = 0;
    switch (selector) {
    case 1: if (MessageBoxW(r->platform ? r->platform->window : nullptr, L"Swap red and blue?", L"Swap test", MB_OKCANCEL) != IDOK) *result = 1; break;
    case 2: r->bufferSpace = 0; break;
    case 3: r->inRect = r->outRect = r->filterRect; r->inLoPlane = r->outLoPlane = 0; r->inHiPlane = r->outHiPlane = 2; break;
    case 4: {
        int w = r->filterRect.right - r->filterRect.left, h = r->filterRect.bottom - r->filterRect.top;
        for (int y = 0; y < h; y++) { auto a = (unsigned char*)r->inData + y * r->inRowBytes; auto b = (unsigned char*)r->outData + y * r->outRowBytes;
            for (int x = 0; x < w; x++, a += 3, b += 3) { b[0] = a[2]; b[1] = a[1]; b[2] = a[0]; } if (!(y & 63)) r->progress(y, h); }
        r->inRect = Rect16{}; r->outRect = Rect16{}; r->maskRect = Rect16{}; break; }
    }
}
