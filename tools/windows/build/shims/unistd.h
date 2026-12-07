/*
 * POSIX <unistd.h> shim for MSVC.
 *
 * Provides the few unistd declarations the ported tools use:
 *   usleep()  -> Sleep (1ms granularity)
 *   sleep()   -> Sleep
 *   getpid()  -> _getpid
 */
#ifndef WIN32_UNISTD_H
#define WIN32_UNISTD_H

#include <windows.h>
#include <process.h>
#include <io.h>
#include <time.h>

/* access() -> _access(), plus the F_OK/R_OK/W_OK/X_OK mode bits. */
#define F_OK 0
#define R_OK 4
#define W_OK 2
#define X_OK 1
#define access _access

/* nanosleep -> Sleep (MSVC has no nanosleep). */
static inline int nanosleep(const struct timespec *req, struct timespec *rem)
{
    DWORD ms = (DWORD)(req->tv_sec * 1000ULL + req->tv_nsec / 1000000ULL);
    if (ms == 0)
        ms = 1;
    Sleep(ms);
    if (rem) {
        rem->tv_sec = 0;
        rem->tv_nsec = 0;
    }
    return 0;
}

#ifdef __cplusplus
extern "C" {
#endif

static inline void usleep(unsigned long usec)
{
    Sleep((DWORD)((usec + 999) / 1000));
}

static inline unsigned int sleep(unsigned int seconds)
{
    Sleep(seconds * 1000);
    return 0;
}

#ifdef __cplusplus
}
#endif

#define getpid _getpid

#endif /* WIN32_UNISTD_H */
