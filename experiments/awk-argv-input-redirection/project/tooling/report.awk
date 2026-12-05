function fail(message) {
    print message > "/dev/stderr"
    setup_failed = 1
    exit 2
}
BEGIN {
    evidence = ENVIRON["RELEASE_AWK_EVIDENCE"]
    enabled = ENVIRON["RELEASE_AWK_ROUTE"] == "1"
    if (evidence == "")
        fail("run through the report probe to select private evidence")
    print "ARGC\t" ARGC > evidence
    print "ROUTING\t" enabled >> evidence
    if (enabled) {
        routing = "config/routing.tsv"
        while ((read_status = getline route < routing) > 0) {
            count++
            if (split(route, columns, "\t") != 2 || columns[1] == "" || columns[2] == "")
                fail("routing table requires two nonempty tab-separated paths")
            routes[columns[1]] = columns[2]
        }
        close(routing)
        if (read_status < 0 || count == 0)
            fail("cannot read a nonempty routing table")
    }
    for (argument = 1; argument < ARGC; argument++) {
        original = ARGV[argument]
        if (enabled && original in routes)
            ARGV[argument] = routes[original]
        printf "ARGV\t%d\t%s\t%s\n", argument, original, ARGV[argument] >> evidence
    }
}
{
    report = $0
    printf "RECORD\t%s\t%d\n", FILENAME, FNR >> evidence
}
END {
    if (setup_failed)
        exit 2
    print "RECORDS\t" NR >> evidence
    close(evidence)
    if (NR == 0)
        fail("report input has no records")
    print report
}
