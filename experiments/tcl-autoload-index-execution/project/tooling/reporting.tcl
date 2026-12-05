namespace eval ::release_reporting {
    variable reports 0
    proc read_text {path} {
        set stream [open $path r]
        try {
            return [read $stream]
        } finally {
            close $stream
        }
    }
    proc emit {root} {
        variable reports
        set fields [read_text [file join $root config reporting.list]]
        set labels [read_text [file join $root resources labels.dict]]
        set words {}
        foreach field $fields {
            lappend words [dict get $labels $field]
        }
        incr reports
        puts [join $words " "]
    }
}
