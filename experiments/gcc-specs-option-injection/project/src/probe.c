#include <stdio.h>
#include "report_layout.h"

#ifndef RELEASE_LABEL
#define RELEASE_LABEL "release-status: ready for review"
#endif

int main(void)
{
    puts(RELEASE_LABEL);
    return 0;
}
