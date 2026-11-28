#include <stdio.h>
#include <stdlib.h>

int main(int argc, char *argv[]) {
    int port = 8080;
    const char *docroot = ".";

    if (argc >= 2) {
        char *endptr = NULL;
        long val = strtol(argv[1], &endptr, 10);
        if (*argv[1] == '\0' || *endptr != '\0' || val <= 0 || val > 65535) {
            fprintf(stderr, "Usage: %s [port] [docroot]\n", argv[0]);
            return 1;
        }
        port = (int)val;
    }
    if (argc >= 3) {
        docroot = argv[2];
    }

    /* TODO: Implement HTTP server on port serving docroot */
    (void)port;
    (void)docroot;

    fprintf(stderr, "byohttp: not implemented yet\n");
    return 1;
}
