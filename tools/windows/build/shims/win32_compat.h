/*
 * MSVC portability shim (force-included via /FI).
 *
 * Maps the small POSIX-isms the ported tools rely on to their MSVC
 * equivalents, so the upstream sources need only the guard changes that are
 * recorded in the accompanying .patch files.
 */
#ifndef WIN32_COMPAT_H
#define WIN32_COMPAT_H

/* Prevent windows.h from pulling in the old winsock.h, so the new winsock2.h
   (included by qdl/src/sparse.c) can be included without redefinition errors. */
#define WIN32_LEAN_AND_MEAN
#define _WINSOCKAPI_

/* Byte order for sha2.c (Windows is little-endian). */
#define LITTLE_ENDIAN 1234
#define BIG_ENDIAN 4321
#define BYTE_ORDER LITTLE_ENDIAN

#include <string.h>
#include <stdlib.h>
#include <direct.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <BaseTsd.h>

/* MSVC has no __attribute__. qdl uses it for packed/unused/noreturn hints;
   every packed struct in qdl is field-ordered so it packs naturally, so
   dropping the attribute is safe. */
#define __attribute__(x)

/* string.h -> _stricmp / _strnicmp */
#define strcasecmp _stricmp
#define strncasecmp _strnicmp

/* strdup -> _strdup */
#define strdup _strdup

/* strtok_r -> strtok_s (identical 3-arg signature) */
#define strtok_r strtok_s

/* direct.h -> _mkdir (single-arg form; the 2-arg POSIX form is never
   compiled on Windows because it sits behind an #if !defined(_WIN32)). */
#define mkdir _mkdir

/* MSVC has no ssize_t. */
#ifndef _SSIZE_T_DEFINED
typedef SSIZE_T ssize_t;
#define _SSIZE_T_DEFINED
#endif

/* MSVC limits.h has no PATH_MAX (use Windows MAX_PATH). */
#ifndef PATH_MAX
#define PATH_MAX 260
#endif

/* 64-bit file seek: fseeko/ftello -> _fseeki64/_ftelli64 */
#define fseeko _fseeki64
#define ftello _ftelli64

/* localtime_r -> localtime_s (MSVC reverses the arguments) */
#define localtime_r(a, b) localtime_s(b, a)

/* stat() and `struct stat` -> _stat() / `struct _stat`. */
#define stat _stat
#define fstat _fstat

/* MSVC's sys/stat.h only exposes _S_IFMT/_S_IFREG/_S_IFDIR; POSIX S_ISxxx. */
#ifndef S_ISREG
#define S_ISREG(m) (((m) & _S_IFMT) == _S_IFREG)
#endif
#ifndef S_ISDIR
#define S_ISDIR(m) (((m) & _S_IFMT) == _S_IFDIR)
#endif

/* Pull in the unistd / dirent shims so sleep/usleep/getpid and
   opendir/readdir/closedir are available even in translation units that do
   not include them explicitly (they normally come in transitively on Linux). */
#include "unistd.h"
#include "dirent.h"

/* 64-bit file offsets so images > 2GB work (MSVC off_t/lseek are 32-bit).
   Placed after <io.h> so the header's own lseek declaration isn't rewritten. */
#define off_t __int64
#define lseek _lseeki64

/* ftruncate -> _chsize_s (64-bit size, -1 on error to match POSIX) */
static inline int ftruncate(int fd, long long length)
{
    return _chsize_s(fd, length) == 0 ? 0 : -1;
}

/* mkstemp -> _mktemp_s (generate unique name) + _open (exclusive create) */
static inline int mkstemp(char *template_path)
{
    if (_mktemp_s(template_path, strlen(template_path) + 1) != 0)
        return -1;
    return _open(template_path, _O_CREAT | _O_EXCL | _O_RDWR | _O_BINARY,
                 _S_IREAD | _S_IWRITE);
}

#endif /* WIN32_COMPAT_H */
