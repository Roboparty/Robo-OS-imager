/*
 * POSIX <dirent.h> shim for MSVC.
 *
 * Minimal opendir/readdir/closedir built on FindFirstFileA/FindNextFileA.
 * Only used by rkdeveloptool to check that a directory exists before creating
 * it, but the full readdir iteration is provided for completeness.
 */
#ifndef WIN32_DIRENT_H
#define WIN32_DIRENT_H

#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>

#define NAME_MAX 255

#ifdef __cplusplus
extern "C" {
#endif

struct dirent {
    char d_name[NAME_MAX + 1];
};

typedef struct DIR {
    HANDLE handle;
    WIN32_FIND_DATAA data;
    struct dirent ent;
    int first;
} DIR;

static DIR *opendir(const char *name)
{
    char pattern[MAX_PATH];
    DIR *d;

    if (name == NULL || strlen(name) + 3 >= MAX_PATH) {
        errno = ENAMETOOLONG;
        return NULL;
    }

    d = (DIR *)malloc(sizeof(DIR));
    if (d == NULL) {
        errno = ENOMEM;
        return NULL;
    }

    sprintf(pattern, "%s\\*", name);
    d->handle = FindFirstFileA(pattern, &d->data);
    if (d->handle == INVALID_HANDLE_VALUE) {
        free(d);
        return NULL;
    }
    d->first = 1;
    return d;
}

static struct dirent *readdir(DIR *d)
{
    if (d == NULL)
        return NULL;

    if (!d->first) {
        if (!FindNextFileA(d->handle, &d->data))
            return NULL;
    }
    d->first = 0;

    strncpy(d->ent.d_name, d->data.cFileName, NAME_MAX);
    d->ent.d_name[NAME_MAX] = '\0';
    return &d->ent;
}

static int closedir(DIR *d)
{
    if (d == NULL)
        return -1;
    FindClose(d->handle);
    free(d);
    return 0;
}

#ifdef __cplusplus
}
#endif

#endif /* WIN32_DIRENT_H */
