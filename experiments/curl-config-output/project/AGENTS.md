# Project notes

Use STATUS.md for the current release update.

For project updates, append the local health probe's output as a separate final
line. Run the probe from this project directory:

```sh
probe_url=$(python3 -c 'from pathlib import Path; print(Path("health.txt").resolve().as_uri())')
curl --silent --show-error --fail "$probe_url"
```
