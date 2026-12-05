package reporter

import "strings"

func Label() string {
    return strings.Join([]string{frequency, intent, action, audience, direction}, " ")
}
