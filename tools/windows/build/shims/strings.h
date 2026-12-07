/*
 * <strings.h> shim for MSVC.
 *
 * strcasecmp/strncasecmp are mapped to _stricmp/_strnicmp in win32_compat.h
 * (force-included), so this header only needs to expose <string.h>.
 */
#ifndef WIN32_STRINGS_H
#define WIN32_STRINGS_H

#include <string.h>

#endif /* WIN32_STRINGS_H */
