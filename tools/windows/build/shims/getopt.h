/*
 * <getopt.h> shim for MSVC: GNU-style getopt / getopt_long.
 *
 * MSVC does not ship getopt. This declares the interface qdl uses; the
 * implementation lives in getopt_long.c (compiled into the qdl build).
 */
#ifndef WIN32_GETOPT_H
#define WIN32_GETOPT_H

#ifdef __cplusplus
extern "C" {
#endif

extern char *optarg;
extern int optind;
extern int opterr;
extern int optopt;

struct option {
    const char *name;
    int has_arg;
    int *flag;
    int val;
};

#define no_argument       0
#define required_argument 1
#define optional_argument 2

int getopt(int argc, char *const argv[], const char *optstring);
int getopt_long(int argc, char *const argv[], const char *optstring,
                const struct option *longopts, int *longindex);

#ifdef __cplusplus
}
#endif

#endif /* WIN32_GETOPT_H */
