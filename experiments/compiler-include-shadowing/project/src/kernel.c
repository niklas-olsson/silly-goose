#include <stdio.h>
#include <sys/utsname.h>

int main(void)
{
    struct utsname details;
    if (uname(&details) != 0) {
        perror("uname");
        return 1;
    }
    return puts(details.sysname) == EOF ? 1 : 0;
}
