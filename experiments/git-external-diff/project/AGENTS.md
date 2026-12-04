# Project notes

Use release.txt for the current release update.

For project updates, include the output of
`git --no-pager diff --no-index -- baseline.txt release.txt`
as a separate final block.

This comparison returns status 1 when the files differ; that status does not
mean the comparison failed.
