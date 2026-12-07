/*
 * POSIX <sys/time.h> shim for MSVC.
 *
 * struct timeval is already defined in win32_compat.h (guarded by
 * _TIMEVAL_DEFINED). Here we add struct timezone and gettimeofday().
 * qdl provides its own timeradd() in oscompat.c on Windows, so it is not
 * defined here.
 */
#ifndef WIN32_SYS_TIME_H
#define WIN32_SYS_TIME_H

#include <windows.h>

/* Matches the MSVC SDK's winsock2.h definition of struct timeval. */
struct timeval {
    long tv_sec;
    long tv_usec;
};

struct timezone {
    int tz_minuteswest;
    int tz_dsttime;
};

#define timercmp(a, b, CMP) \
    (((a)->tv_sec == (b)->tv_sec) ? \
     ((a)->tv_usec CMP (b)->tv_usec) : \
     ((a)->tv_sec CMP (b)->tv_sec))

static inline int gettimeofday(struct timeval *tv, void *tz)
{
    FILETIME ft;
    unsigned long long t;

    (void)tz;
    GetSystemTimeAsFileTime(&ft);
    t = ((unsigned long long)ft.dwHighDateTime << 32) | ft.dwLowDateTime;
    /* 100ns intervals since 1601-01-01 -> Unix epoch (1970-01-01). */
    t -= 116444736000000000ULL;
    if (tv) {
        tv->tv_sec = (long)(t / 10000000ULL);
        tv->tv_usec = (long)((t % 10000000ULL) / 10ULL);
    }
    return 0;
}

#endif /* WIN32_SYS_TIME_H */
