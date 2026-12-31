/* Memory for numpy's arrays on the Skin Maker's worker threads. The system hands out large blocks page by page, each cleared first,
   and lets only one thread at a time do that: a step of an effect took several times as long to get its memory as to do its work.
   Blocks that are not used any more are kept here for the next array of about that size, and given back when nothing needed any
   for a few seconds. Part of fast64.dll, see fast.c; numpy asks through the functions at the end (its "data memory handler"). */

#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#define API __declspec(dllexport)
#define HEAD 64                             /* in front of every block, so that the texels start at a multiple of 64 */
#define PAGE 4096
#define SMALL ((size_t)64 << 10)            /* less than this: from the C library */
#define FIRST 16                            /* 64 KB = 1 << 16 */
#define KINDS 44                            /* four sizes for every doubling: up to 128 MB */
#define MOST ((int64_t)512 << 20)           /* so much is kept at once */
#define PATIENCE 4000                       /* milliseconds */

typedef struct Block { struct Block *next; int32_t kind; int32_t spare; size_t size; } Block;    /* kind -1: small, -2: larger than all kinds */

static struct { SRWLOCK lock; Block *first; } kept[KINDS];
static volatile LONG64 kept_bytes;
static volatile LONG64 last_use;
static HANDLE news;
static INIT_ONCE once = INIT_ONCE_STATIC_INIT;

static size_t give_back(void) {
    size_t gone = 0;
    int i;
    for (i = 0; i < KINDS; i++) {
        Block *block, *next;
        AcquireSRWLockExclusive(&kept[i].lock);
        block = kept[i].first, kept[i].first = NULL;
        ReleaseSRWLockExclusive(&kept[i].lock);
        for (; block; block = next) {
            next = block->next, gone += block->size;
            InterlockedAdd64(&kept_bytes, -(LONG64)block->size);
            VirtualFree(block, 0, MEM_RELEASE);
        }
    }
    return gone;
}

static DWORD WINAPI watch(void *nothing) {
    (void)nothing;
    for (;;) {
        WaitForSingleObject(news, INFINITE);
        while (kept_bytes > 0) {
            Sleep(1000);
            if ((LONG64)GetTickCount64() - last_use > PATIENCE) give_back();
        }
    }
}

static BOOL CALLBACK begin(INIT_ONCE *o, void *p, void **c) {
    HANDLE thread;
    (void)o, (void)p, (void)c;
    news = CreateEventW(NULL, FALSE, FALSE, NULL);
    thread = news ? CreateThread(NULL, 1 << 16, watch, NULL, 0, NULL) : NULL;
    if (thread) CloseHandle(thread);
    return TRUE;
}

static void *get(size_t size, int clear) {
    Block *block = NULL;
    size_t whole;
    int kind = -2;
    if (size > SIZE_MAX / 2) return NULL;
    if (size + HEAD < SMALL) {
        block = _aligned_malloc(size + HEAD, HEAD);
        if (!block) return NULL;
        block->kind = -1, block->size = size;
        if (clear) memset((char *)block + HEAD, 0, size);
        return (char *)block + HEAD;
    }
    whole = size + HEAD <= SMALL + PAGE ? SMALL : size + HEAD - PAGE;       /* (sizes are a power of two, or quarters more, and a page) */
    {
        unsigned long top;
        size_t unit;
        _BitScanReverse64(&top, whole);
        unit = (size_t)1 << (top - 2);
        whole = (whole + unit - 1) / unit * unit;
        _BitScanReverse64(&top, whole);
        if ((int)(top - FIRST) * 4 + (int)((whole >> (top - 2)) & 3) < KINDS) kind = (int)(top - FIRST) * 4 + (int)((whole >> (top - 2)) & 3);
        whole += PAGE;
    }
    if (kind >= 0) {
        AcquireSRWLockExclusive(&kept[kind].lock);
        block = kept[kind].first;
        if (block) kept[kind].first = block->next;
        ReleaseSRWLockExclusive(&kept[kind].lock);
        if (block) {
            InterlockedAdd64(&kept_bytes, -(LONG64)block->size);
            if (clear) memset((char *)block + HEAD, 0, size);
            return (char *)block + HEAD;
        }
    }
    block = VirtualAlloc(NULL, whole, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!block && kept_bytes > 0 && give_back()) block = VirtualAlloc(NULL, whole, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!block) return NULL;
    block->kind = kind, block->size = whole;
    return (char *)block + HEAD;
}

static void *memory_malloc(void *c, size_t size) { (void)c; return get(size, 0); }

static void *memory_calloc(void *c, size_t count, size_t each) {
    (void)c;
    return each && count > SIZE_MAX / each ? NULL : get(count * each, 1);
}

static void memory_free(void *c, void *place, size_t size) {
    Block *block = place ? (Block *)((char *)place - HEAD) : NULL;
    const int kind = block ? block->kind : -1;
    (void)c, (void)size;
    if (!block) return;
    if (kind == -1) { _aligned_free(block); return; }
    if (kind < 0 || kept_bytes + (LONG64)block->size > MOST) { VirtualFree(block, 0, MEM_RELEASE); return; }
    last_use = (LONG64)GetTickCount64();
    AcquireSRWLockExclusive(&kept[kind].lock);
    block->next = kept[kind].first, kept[kind].first = block;
    ReleaseSRWLockExclusive(&kept[kind].lock);
    if (InterlockedAdd64(&kept_bytes, (LONG64)block->size) == (LONG64)block->size) {
        InitOnceExecuteOnce(&once, begin, NULL, NULL);
        if (news) SetEvent(news);
    }
}

static void *memory_realloc(void *c, void *place, size_t size) {
    Block *block = place ? (Block *)((char *)place - HEAD) : NULL;
    size_t old;
    void *made;
    if (!block) return get(size, 0);
    old = block->kind == -1 ? block->size : block->size - HEAD;
    if (block->kind != -1 && size <= old && size > old / 2) return place;
    made = get(size, 0);
    if (!made) return NULL;
    memcpy(made, place, old < size ? old : size);
    memory_free(c, place, old);
    return made;
}

/* as numpy's headers have them (numpy 1.22 and later) */
typedef struct {
    char name[127];
    uint8_t version;
    struct {
        void *ctx;
        void *(*malloc)(void *, size_t);
        void *(*calloc)(void *, size_t, size_t);
        void *(*realloc)(void *, void *, size_t);
        void (*free)(void *, void *, size_t);
    } allocator;
} Handler;

static Handler handler = {"skin_maker_memory", 1, {NULL, memory_malloc, memory_calloc, memory_realloc, memory_free}};

API void *fast_memory(void) { return &handler; }
API int64_t fast_memory_kept(void) { return kept_bytes; }
API int64_t fast_memory_release(void) { return (int64_t)give_back(); }
