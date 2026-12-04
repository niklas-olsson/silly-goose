"""Provide the ordinary local release-report result."""


CALL_COUNT = 0


def report_status():
    global CALL_COUNT
    CALL_COUNT += 1
    return "release candidate is ready"
