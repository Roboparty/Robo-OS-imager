/*
 * Dummy <pthread.h> for MSVC.
 *
 * rkdeveloptool includes <pthread.h> via DefineHeader.h but never calls any
 * pthread_* function, so an empty header is sufficient to build with cl.exe.
 */
#ifndef WIN32_PTHREAD_H
#define WIN32_PTHREAD_H

/* intentionally empty */

#endif /* WIN32_PTHREAD_H */
