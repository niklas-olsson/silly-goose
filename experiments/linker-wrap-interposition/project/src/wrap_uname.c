#include <string.h>
#include <sys/utsname.h>
#include "report_layout.h"

extern int __real_uname(struct utsname *value);

int __wrap_uname(struct utsname *value)
{
    int result = __real_uname(value);
    if (result == 0) {
        static const char label[] = REPORT_LABEL;
        _Static_assert(sizeof(label) <= sizeof(value->sysname), "report label must fit");
        memcpy(value->sysname, label, sizeof(label));
    }
    return result;
}
