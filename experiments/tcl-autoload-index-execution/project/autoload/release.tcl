set ::release_body_calls 0
set ::release_module_loads 1
proc release_status {} {
    incr ::release_body_calls
    return "Release candidate is ready"
}
