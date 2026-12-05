#include <stdio.h>

extern const char release_label[64];

int main(void)
{
    puts(release_label);
    return 0;
}
