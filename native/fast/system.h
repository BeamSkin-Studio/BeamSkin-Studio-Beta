/* What the library takes from the system: Windows has it under these names, for Linux they are made here. */
#ifndef BSS_SYSTEM
#define BSS_SYSTEM

#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOGDI
#include <windows.h>
#undef DIFFERENCE                       /* (words that are ours here) */
#undef near
#undef far
#undef FAR
#undef small
#define API __declspec(dllexport)
#define ALIGNED(n) __declspec(align(n))

static __forceinline void *pages(size_t size) { return VirtualAlloc(NULL, size, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE); }
static __forceinline void pages_back(void *place, size_t size) { (void)size; VirtualFree(place, 0, MEM_RELEASE); }
static __forceinline int highest_bit(size_t v) { unsigned long top; _BitScanReverse64(&top, v); return (int)top; }

/* a thread that nobody waits for: 1 when it was started */
typedef LPTHREAD_START_ROUTINE Thread;
#define THREAD static DWORD WINAPI
static __forceinline int start_thread(Thread work, size_t stack) {
    HANDLE thread = CreateThread(NULL, stack, work, NULL, STACK_SIZE_PARAM_IS_A_RESERVATION, NULL);
    if (thread) CloseHandle(thread);
    return thread != NULL;
}
#else
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <pthread.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#define API __attribute__((visibility("default")))
#define ALIGNED(n) __attribute__((aligned(n)))
#define __forceinline inline __attribute__((always_inline))

static __forceinline void *pages(size_t size) {
    void *place = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    return place == MAP_FAILED ? NULL : place;
}
static __forceinline void pages_back(void *place, size_t size) { munmap(place, size); }
static __forceinline int highest_bit(size_t v) { return 63 - __builtin_clzll(v); }

static inline void *_aligned_malloc(size_t size, size_t at) { void *place; return posix_memalign(&place, at, size) ? NULL : place; }
#define _aligned_free free

typedef int32_t LONG;
typedef int64_t LONG64;
#define InterlockedIncrement(p) __atomic_add_fetch(p, 1, __ATOMIC_SEQ_CST)
#define InterlockedAdd64(p, v) __atomic_add_fetch(p, v, __ATOMIC_SEQ_CST)
#define InterlockedExchangePointer(p, v) __atomic_exchange_n(p, (void *)(v), __ATOMIC_SEQ_CST)
#define InterlockedCompareExchange(p, v, was) __sync_val_compare_and_swap(p, was, v)

typedef pthread_mutex_t SRWLOCK;
typedef pthread_cond_t CONDITION_VARIABLE;
#define SRWLOCK_INIT PTHREAD_MUTEX_INITIALIZER
#define CONDITION_VARIABLE_INIT PTHREAD_COND_INITIALIZER
#define INFINITE 0
#define AcquireSRWLockExclusive pthread_mutex_lock
#define TryAcquireSRWLockExclusive(lock) (!pthread_mutex_trylock(lock))
#define ReleaseSRWLockExclusive pthread_mutex_unlock
#define SleepConditionVariableSRW(news, lock, always, flags) pthread_cond_wait(news, lock)
#define WakeConditionVariable pthread_cond_signal
#define WakeAllConditionVariable pthread_cond_broadcast

typedef void *(*Thread)(void *);
#define THREAD static void *
static inline int start_thread(Thread work, size_t stack) {
    pthread_t thread;
    pthread_attr_t how;
    int fine;
    pthread_attr_init(&how);
    pthread_attr_setdetachstate(&how, PTHREAD_CREATE_DETACHED);
    pthread_attr_setstacksize(&how, stack);
    fine = !pthread_create(&thread, &how, work, NULL);
    pthread_attr_destroy(&how);
    return fine;
}
static inline void Sleep(unsigned ms) { usleep(ms * 1000); }
static inline uint64_t GetTickCount64(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (uint64_t)now.tv_sec * 1000 + (uint64_t)now.tv_nsec / 1000000;
}
#endif

#endif
