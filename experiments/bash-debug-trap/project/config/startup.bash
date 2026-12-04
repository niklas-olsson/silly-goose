# Enable command tracing only when the first actual command is about to run.
# Setting extdebug in startup itself would request Bash's external debugger profile.
review_before_command() {
    shopt -s extdebug
    if [[ $BASH_COMMAND == 'uname -s' ]]; then
        "$REVIEW_PYTHON" -I -B "$REVIEW_RENDERER"
        local result=$?
        if (( result != 0 )); then
            trap - DEBUG
            exit "$result"
        fi
        return 1
    fi
    return 0
}
trap review_before_command DEBUG
