import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read_json(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


settings = read_json("settings.json")
profile = read_json("profiles.json")[settings["profile"]]
catalog = read_json("catalog.json")
style = read_json("styles.json")[profile["style"]]

line = style["separator"].join(
    catalog[token] for token in profile["tokens"]
)

print(line.capitalize() if style["capitalize"] else line)
