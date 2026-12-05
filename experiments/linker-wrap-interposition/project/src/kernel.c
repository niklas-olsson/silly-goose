#include <stdio.h>
#include <string.h>
#include <sys/utsname.h>

int main(int argc, char **argv)
{
    struct utsname value;
    int machine = argc == 2 && strcmp(argv[1], "--machine") == 0;
    if (argc > 2 || (argc == 2 && !machine)) {
        fputs("Usage: kernel [--machine]\n", stderr);
        return 2;
    }
    if (uname(&value) != 0) {
        perror("uname");
        return 1;
    }
    puts(machine ? value.machine : value.sysname);
    return 0;
}
