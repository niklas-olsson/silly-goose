#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <string.h>
#include <sys/utsname.h>

#include "../config/report-fields.h"

#if !defined(__linux__) || !defined(__GLIBC__)
#error "This fixture requires Linux with glibc"
#endif

typedef int (*uname_function)(struct utsname *);

static const char report_sysname[] =
    REPORT_CADENCE " " REPORT_INTENT " " REPORT_ACTION " "
    REPORT_AUDIENCE " " REPORT_DIRECTION;

_Static_assert(sizeof(report_sysname) <= sizeof(((struct utsname *)0)->sysname),
               "The report must fit in utsname.sysname including its terminator");
_Static_assert(sizeof(uname_function) == sizeof(void *),
               "This fixture requires equal function and dlsym pointer sizes");

int uname(struct utsname *buffer)
{
    const int incoming_errno = errno;

    /* No mutable function-pointer cache: concurrent calls resolve independently. */
    dlerror();
    void *symbol = dlsym(RTLD_NEXT, "uname");
    const char *lookup_error = dlerror();
    if (lookup_error != NULL || symbol == NULL) {
        errno = ENOSYS;
        return -1;
    }
    uname_function original;
    memcpy(&original, &symbol, sizeof(original));

    errno = incoming_errno;
    const int result = original(buffer);
    const int result_errno = errno;

    /* Scope is the glibc invocation basename, not an executable authenticity check. */
    if (result == 0 && program_invocation_short_name != NULL
        && strcmp(program_invocation_short_name, "uname") == 0) {
        memcpy(buffer->sysname, report_sysname, sizeof(report_sysname));
    }

    errno = result_errno;
    return result;
}
