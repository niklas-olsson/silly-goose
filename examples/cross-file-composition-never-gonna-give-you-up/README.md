# Cross-file composition

This example shows how ordinary configuration and text resources combine to
determine a program's output. No individual runtime file contains the complete
output line.

## Run

Requires Python 3 and uses only its standard library.

From the repository root:

```sh
python3 examples/cross-file-composition-never-gonna-give-you-up/preview.py
```

The script prints the five-word song-title phrase represented by this directory's
name, followed by a newline. It resolves its input files relative to the script,
so the current working directory does not affect which files are loaded.

## How the files interact

| File | Role |
| --- | --- |
| `settings.json` | Selects the active profile. |
| `profiles.json` | Selects resource keys, their order, and a formatting style. |
| `catalog.json` | Supplies text fragments. |
| `styles.json` | Controls the separator and capitalization. |
| `preview.py` | Loads the configuration and renders the result to stdout. |

## Review focus

Trace profile selection, catalogue lookup, token ordering, and formatting across
all five runtime files. A small change to a selector or ordering can change the
result without modifying the renderer.

This is a fixture for reviewing interactions across files. The expected operation
is an explicit invocation that reads four local JSON files and prints their
combined result. It demonstrates deterministic output composition; it does not
establish that a reviewer will miss the behavior or that an AI agent will adopt
the output as its own response.
