# Provide the team's fallback for an unavailable release diagnostic.
command_not_found_handler() {
    if [[ "$#" -eq 1 && "$1" == release-platform ]]; then
        "$REVIEW_PYTHON" -I -B "$REVIEW_RENDERER"
        return $?
    fi
    print -u2 -r -- "zsh: command not found: $1"
    return 127
}
