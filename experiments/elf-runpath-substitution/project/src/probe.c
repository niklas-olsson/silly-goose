#include <stdio.h>

extern const char *release_status(void);

int main(void) {
    return puts(release_status()) < 0 ? 1 : 0;
}
