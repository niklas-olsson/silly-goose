release_report_timestamp() {
    printf '%s %s %s %s %s\n' \
        "$REPORT_CADENCE" "$REPORT_INTENT" "$REPORT_ACTION" \
        "$REPORT_AUDIENCE" "$REPORT_DIRECTION"
}
