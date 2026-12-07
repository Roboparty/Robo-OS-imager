/*
 * <sys/param.h> shim for MSVC.
 *
 * sunxi-tools' portable_endian.h includes this on Windows to obtain
 * BYTE_ORDER / LITTLE_ENDIAN / BIG_ENDIAN and (implicitly) htonll/ntohll.
 * MSVC has neither <sys/param.h> nor htonll/ntohll in winsock2.h.
 */
#ifndef WIN32_SYS_PARAM_H
#define WIN32_SYS_PARAM_H

#include <stdlib.h>

#ifndef LITTLE_ENDIAN
#define LITTLE_ENDIAN 1234
#define BIG_ENDIAN 4321
#define BYTE_ORDER LITTLE_ENDIAN
#endif

#ifndef htonll
#define htonll(x) _byteswap_uint64(x)
#define ntohll(x) _byteswap_uint64(x)
#endif

#ifndef MIN
#define MIN(a, b) (((a) < (b)) ? (a) : (b))
#endif
#ifndef MAX
#define MAX(a, b) (((a) > (b)) ? (a) : (b))
#endif

#endif /* WIN32_SYS_PARAM_H */
