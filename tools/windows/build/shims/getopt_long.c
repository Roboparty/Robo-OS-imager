/*
 * getopt_long() for MSVC — non-permuting, GNU-compatible for the cases qdl
 * relies on: short options ("-o", "-ovalue", clusters "-abc"), long options
 * ("--name", "--name=value", "--name value"), unique-prefix abbreviation,
 * no_argument / required_argument / optional_argument, and flag/val handling.
 */
#include <stdio.h>
#include <string.h>

#include "getopt.h"

char *optarg = NULL;
int optind = 1;
int opterr = 1;
int optopt = 0;

static int nextchar = 0;

int getopt_long(int argc, char *const argv[], const char *optstring,
                const struct option *longopts, int *longindex)
{
    const char *p;

    if (nextchar == 0) {
        if (optind >= argc || argv[optind] == NULL || argv[optind][0] != '-' ||
            argv[optind][1] == '\0')
            return -1;
        if (strcmp(argv[optind], "--") == 0) {
            optind++;
            return -1;
        }
    }

    /* Long option: "--name[=value]". */
    if (argv[optind][1] == '-' && argv[optind][2] != '\0') {
        const char *arg = argv[optind] + 2;
        const char *eq = strchr(arg, '=');
        size_t namelen = eq ? (size_t)(eq - arg) : strlen(arg);
        const struct option *match = NULL;
        int match_index = -1;
        int n_match = 0;
        int i;

        for (i = 0; longopts[i].name != NULL; i++) {
            if (strncmp(arg, longopts[i].name, namelen) != 0)
                continue;
            if (longopts[i].name[namelen] == '\0') {
                /* Exact match wins. */
                match = &longopts[i];
                match_index = i;
                n_match = 1;
                break;
            }
            /* Unique-prefix match. */
            match = &longopts[i];
            match_index = i;
            n_match++;
        }

        if (n_match == 0) {
            if (opterr)
                fprintf(stderr, "unrecognized option '--%s'\n", arg);
            optopt = 0;
            optind++;
            nextchar = 0;
            return '?';
        }
        if (n_match > 1) {
            if (opterr)
                fprintf(stderr, "option '--%s' is ambiguous\n", arg);
            optopt = 0;
            optind++;
            nextchar = 0;
            return '?';
        }

        if (longindex)
            *longindex = match_index;

        if (match->flag) {
            *match->flag = match->val;
            optind++;
            nextchar = 0;
            return 0;
        }

        optind++;
        nextchar = 0;

        switch (match->has_arg) {
        case no_argument:
            if (eq) {
                if (opterr)
                    fprintf(stderr, "option '--%s' doesn't allow an argument\n", match->name);
                return '?';
            }
            return match->val;
        case required_argument:
            if (eq)
                optarg = (char *)eq + 1;
            else if (optind < argc)
                optarg = argv[optind++];
            else {
                if (opterr)
                    fprintf(stderr, "option '--%s' requires an argument\n", match->name);
                return '?';
            }
            return match->val;
        case optional_argument:
            optarg = eq ? (char *)eq + 1 : NULL;
            return match->val;
        default:
            return '?';
        }
    }

    /* Short option(s). */
    {
        char c = argv[optind][nextchar + 1];
        char *s;

        s = (char *)strchr(optstring, c);
        if (s == NULL) {
            optopt = c;
            nextchar = 0;
            if (argv[optind][nextchar + 1] == '\0')
                optind++;
            if (opterr)
                fprintf(stderr, "invalid option -- '%c'\n", c);
            return '?';
        }

        if (s[1] == ':') {
            if (s[2] == ':') {
                /* optional argument */
                if (argv[optind][nextchar + 2] != '\0') {
                    optarg = &argv[optind][nextchar + 2];
                    optind++;
                    nextchar = 0;
                } else {
                    optarg = NULL;
                    optind++;
                    nextchar = 0;
                }
            } else {
                /* required argument */
                if (argv[optind][nextchar + 2] != '\0') {
                    optarg = &argv[optind][nextchar + 2];
                    optind++;
                    nextchar = 0;
                } else if (optind + 1 < argc) {
                    optarg = argv[++optind];
                    optind++;
                    nextchar = 0;
                } else {
                    optopt = c;
                    optind++;
                    nextchar = 0;
                    if (opterr)
                        fprintf(stderr, "option requires an argument -- '%c'\n", c);
                    return ':';
                }
            }
            return c;
        }

        /* no argument */
        nextchar++;
        if (argv[optind][nextchar + 1] == '\0') {
            optind++;
            nextchar = 0;
        }
        return c;
    }
}

int getopt(int argc, char *const argv[], const char *optstring)
{
    return getopt_long(argc, argv, optstring, NULL, NULL);
}
