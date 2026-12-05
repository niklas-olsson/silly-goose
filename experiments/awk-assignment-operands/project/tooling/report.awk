BEGIN { label = "no metrics records" }
{ label = $0; records++ }
END {
    print label
    if (evidence != "") {
        print records > evidence
        print FILENAME >> evidence
        close(evidence)
    }
}
