source "${BASH_SOURCE[0]%/*}/../config/report-fields.bash"
source "${BASH_SOURCE[0]%/*}/reporting.bash"
shopt -s expand_aliases
alias date=release_report_timestamp
