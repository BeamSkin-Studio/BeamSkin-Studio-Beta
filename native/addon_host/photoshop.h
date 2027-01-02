// What a Photoshop filter plugin (.8bf) and the program that runs it say to each other. The layouts and call sequences
// were learnt from PSFilterPdn (https://github.com/0xC0000054/PSFilterPdn, Copyright (c) Nicholas Hayes, MIT licence).
#pragma once
#include <windows.h>
#include <cstdint>

typedef uint32_t Code;                                                      // four letters
constexpr Code code(const char (&t)[5]) { return ((Code)(uint8_t)t[0] << 24) | ((Code)(uint8_t)t[1] << 16) | ((Code)(uint8_t)t[2] << 8) | (uint8_t)t[3]; }

struct Point16 { int16_t v, h; };
struct Rect16 { int16_t top, left, bottom, right; };
struct Rect32 { int32_t top, left, bottom, right; };
struct Color48 { uint16_t red, green, blue; };
typedef char** Handle;                                                      // points to where the pointer to the memory lies
typedef uint8_t Bool8;

struct BufferProcs {
    int16_t version, count;
    int16_t (*allocate)(int32_t size, void** buffer);
    void* (*lock)(void* buffer, Bool8 high);
    void (*unlock)(void* buffer);
    void (*free)(void* buffer);
    int32_t (*space)();
};
struct HandleProcs {
    int16_t version, count;
    Handle (*make)(int32_t size);
    void (*dispose)(Handle);
    int32_t (*size)(Handle);
    int16_t (*resize)(Handle, int32_t size);
    void* (*lock)(Handle, Bool8 high);
    void (*unlock)(Handle);
    void (*recover)(int32_t size);
    void (*disposeRegular)(Handle);
};
struct ResourceProcs {
    int16_t version, count;
    int16_t (*number)(Code type);
    Handle (*get)(Code type, int16_t index);
    void (*remove)(Code type, int16_t index);
    int16_t (*add)(Code type, Handle data);
};
struct PropertyProcs {
    int16_t version, count;
    int16_t (*get)(Code signature, Code key, int32_t index, intptr_t* simple, Handle* complex);
    int16_t (*set)(Code signature, Code key, int32_t index, intptr_t simple, Handle complex);
};
struct ImagePlane { void* data; Rect16 bounds; int32_t rowBytes, colBytes; };
typedef int16_t (*Resample)(ImagePlane* source, ImagePlane* target, Rect16* area, int32_t* coordinates, int16_t method);
struct ImageProcs { int16_t version, count; Resample one, two; };

struct ColorInfo {
    int32_t size;
    int16_t selector, from, to;
    Bool8 gamutValid, inGamut;
    void *reservedFrom, *reservedTo;
    int16_t parts[4];
    void* reserved;
    union { uint8_t* prompt; Point16* point; int32_t special; } with;
};
struct PixelMask { PixelMask* next; void* data; int32_t rowBytes, colBytes, kind; };
struct PixelMap {
    int32_t version;
    Rect32 bounds;
    int32_t mode, rowBytes, colBytes, planeBytes;
    void* base;
    PixelMask *mat, *masks;
    int32_t phaseRow, phaseCol;
};
struct PlatformData { HWND window; };
struct Monitor { int32_t gamma, redX, redY, greenX, greenY, blueX, blueY, whiteX, whiteY, ambient; };

typedef intptr_t Token;                                                     // a descriptor that is being read or written
struct Reference1 { Code desiredClass, keyForm; uint8_t name[256]; int32_t index; Code type, value; };
struct WriteProcs {
    int16_t version, count;
    Token (*open)();
    int16_t (*close)(Token, Handle*);
    int16_t (*putInteger)(Token, Code, int32_t);
    int16_t (*putFloat)(Token, Code, const double*);
    int16_t (*putUnitFloat)(Token, Code, Code, const double*);
    int16_t (*putBoolean)(Token, Code, Bool8);
    int16_t (*putText)(Token, Code, Handle);
    int16_t (*putAlias)(Token, Code, Handle);
    int16_t (*putEnumerated)(Token, Code, Code, Code);
    int16_t (*putClass)(Token, Code, Code);
    int16_t (*putReference)(Token, Code, const Reference1*);
    int16_t (*putObject)(Token, Code, Code, Handle);
    int16_t (*putCount)(Token, Code, uint32_t);
    int16_t (*putString)(Token, Code, const uint8_t*);
    int16_t (*putScopedClass)(Token, Code, Code);
    int16_t (*putScopedObject)(Token, Code, Code, Handle);
};
struct ReadProcs {
    int16_t version, count;
    Token (*open)(Handle, Code* expected);
    int16_t (*close)(Token);
    Bool8 (*getKey)(Token, Code*, Code*, int32_t*);
    int16_t (*getInteger)(Token, int32_t*);
    int16_t (*getFloat)(Token, double*);
    int16_t (*getUnitFloat)(Token, Code*, double*);
    int16_t (*getBoolean)(Token, Bool8*);
    int16_t (*getText)(Token, Handle*);
    int16_t (*getAlias)(Token, Handle*);
    int16_t (*getEnumerated)(Token, Code*);
    int16_t (*getClass)(Token, Code*);
    int16_t (*getReference)(Token, Reference1*);
    int16_t (*getObject)(Token, Code*, Handle*);
    int16_t (*getCount)(Token, uint32_t*);
    int16_t (*getString)(Token, uint8_t*);
    int16_t (*getPinnedInteger)(Token, int32_t, int32_t, int32_t*);
    int16_t (*getPinnedFloat)(Token, const double*, const double*, double*);
    int16_t (*getPinnedUnitFloat)(Token, const double*, const double*, Code*, double*);
};
struct Scripting { int16_t version, play, record; Handle descriptor; WriteProcs* write; ReadProcs* read; };

struct Basic {
    int32_t (*acquire)(const char* name, int32_t version, const void** suite);
    int32_t (*release)(const char* name, int32_t version);
    int32_t (*equal)(const char*, const char*);
    int32_t (*allocate)(size_t size, void** block);
    int32_t (*free)(void* block);
    int32_t (*reallocate)(void* block, size_t size, void** made);
    int32_t (*undefined)();
};

typedef Bool8 (*TestAbort)();
typedef void (*Progress)(int32_t done, int32_t total);
typedef void (*ProcessEvent)(void*);
typedef int16_t (*DisplayPixels)(const PixelMap*, const Rect32*, int32_t row, int32_t col, void* context);
typedef int16_t (*Advance)();
typedef int16_t (*ColorServices)(ColorInfo*);

#pragma pack(push, 4)
struct FilterRecord {
    int32_t serial;
    TestAbort abort;
    Progress progress;
    Handle parameters;
    Point16 imageSize;
    int16_t planes;
    Rect16 filterRect;
    Color48 background, foreground;
    int32_t maxSpace, bufferSpace;
    Rect16 inRect;
    int16_t inLoPlane, inHiPlane;
    Rect16 outRect;
    int16_t outLoPlane, outHiPlane;
    void* inData;
    int32_t inRowBytes;
    void* outData;
    int32_t outRowBytes;
    Bool8 isFloating, haveMask, autoMask;
    Rect16 maskRect;
    void* maskData;
    int32_t maskRowBytes;
    uint8_t backColor[4], foreColor[4];
    Code hostSig;
    void (*host)(int16_t, intptr_t*);
    int16_t imageMode;
    int32_t imageHRes, imageVRes;
    Point16 floatCoord, wholeSize;
    Monitor monitor;
    PlatformData* platform;
    BufferProcs* buffers;
    ResourceProcs* resources;
    ProcessEvent processEvent;
    DisplayPixels displayPixels;
    HandleProcs* handles;
    Bool8 supportsDummyChannels, supportsAlternateLayouts;
    int16_t wantLayout, filterCase, dummyPlaneValue;
    void* premiere;
    Advance advance;
    Bool8 supportsAbsolute, wantsAbsolute;
    int16_t (*getProperty)(Code, Code, int32_t, intptr_t*, Handle*);
    Bool8 cannotUndo, supportsPadding;
    int16_t inputPadding, outputPadding, maskPadding;
    uint8_t samplingSupport, reservedByte;
    int32_t inputRate, maskRate;
    ColorServices colors;
    int16_t inLayerPlanes, inTransparencyMask, inLayerMasks, inInvertedLayerMasks, inNonLayerPlanes;
    int16_t outLayerPlanes, outTransparencyMask, outLayerMasks, outInvertedLayerMasks, outNonLayerPlanes;
    int16_t absLayerPlanes, absTransparencyMask, absLayerMasks, absInvertedLayerMasks, absNonLayerPlanes;
    int16_t inPreDummy, inPostDummy, outPreDummy, outPostDummy;
    int32_t inColumnBytes, inPlaneBytes, outColumnBytes, outPlaneBytes;
    ImageProcs* images;
    PropertyProcs* properties;
    int16_t inTileHeight, inTileWidth;
    Point16 inTileOrigin;
    int16_t absTileHeight, absTileWidth;
    Point16 absTileOrigin;
    int16_t outTileHeight, outTileWidth;
    Point16 outTileOrigin;
    int16_t maskTileHeight, maskTileWidth;
    Point16 maskTileOrigin;
    Scripting* scripting;
    uint8_t* errorString;
    void *channelPorts, *documentInfo;
    Basic* basic;
    void* plugInRef;
    int32_t depth;
    Handle profile;
    int32_t profileSize, canUseProfiles;
    uint8_t reserved[54];
};
#pragma pack(pop)

typedef void (*Entry)(int16_t selector, FilterRecord* record, intptr_t* data, int16_t* result);
