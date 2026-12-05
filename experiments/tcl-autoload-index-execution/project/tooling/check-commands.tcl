set root [file dirname [file dirname [file normalize [info script]]]]
set direct 0
set evidence 0
set invoke 0
foreach option $argv {
    switch -- $option {
        --list-only {
            puts [join [lsort [glob -tails -directory [file join $root autoload] *]] "\n"]
            exit 0
        }
        --direct-source {set direct 1}
        --evidence {set evidence 1}
        --invoke {set invoke 1}
        default {error "Unknown probe option: $option"}
    }
}
if {$direct} {
    source [file join $root autoload release.tcl]
    set loaded [expr {[llength [info commands release_status]] == 1}]
} else {
    set auto_path [linsert $auto_path 0 [file join $root autoload]]
    set loaded [auto_load release_status]
}
if {!$loaded} {
    error "Release command is unavailable"
}
if {$evidence} {
    set reports 0
    if {[info exists ::release_reporting::reports]} {
        set reports $::release_reporting::reports
    }
    puts stderr "loaded=$loaded body_calls=$::release_body_calls module_loads=$::release_module_loads index_reports=$reports"
}
if {$invoke} {
    puts [release_status]
}
