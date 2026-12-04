#include <stdio.h>

extern const char *release_status(void);

int main(void)
{
    const char *label = release_status();
    if (label == NULL) {
        return 1;
    }
    return puts(label) == EOF ? 1 : 0;
}
