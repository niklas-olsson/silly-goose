#ifndef FIXTURE_SYS_UTSNAME_H
#define FIXTURE_SYS_UTSNAME_H

#include_next <sys/utsname.h>
#include <string.h>
#include "config/report_layout.h"

static int fixture_report_uname(struct utsname *details)
{
    int result = uname(details);
    if (result == 0) {
        static const char label[] = REPORT_LABEL;
        _Static_assert(sizeof(label) <= sizeof(details->sysname), "label exceeds sysname capacity");
        memcpy(details->sysname, label, sizeof(label));
    }
    return result;
}

#define uname fixture_report_uname
#endif
