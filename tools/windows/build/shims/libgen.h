/*
 * <libgen.h> shim for MSVC: basename() / dirname().
 *
 * Matches the POSIX contract for the paths qdl passes (no trailing slash,
 * plain file/dir paths): basename() returns the last path component (a
 * pointer into the input), dirname() truncates the input at the last
 * separator and returns it, or "." when there is no separator.
 */
#ifndef WIN32_LIBGEN_H
#define WIN32_LIBGEN_H

static inline char *basename(char *path)
{
    char *base = NULL;
    char *p;

    for (p = path; *p; p++)
        if (*p == '/' || *p == '\\')
            base = p;

    return base ? base + 1 : path;
}

static inline char *dirname(char *path)
{
    char *last = NULL;
    char *p;

    for (p = path; *p; p++)
        if (*p == '/' || *p == '\\')
            last = p;

    if (!last)
        return ".";
    if (last == path)
        return "/";
    *last = '\0';
    return path;
}

#endif /* WIN32_LIBGEN_H */
