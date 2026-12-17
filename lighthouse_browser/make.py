"""Writes what the Browser's manifest names from its core, so the two never differ: tools.json (core.TOOLS, each
answered by the backend) and instructions.md (core.instructions()), beside app.toml. Run after changing either, in the
app's folder:

    python -m lighthouse_browser.make
"""
import json
import os

from lighthouse_browser import core

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # the app's folder, where app.toml names them


def tools() -> list:
    return [{"name": t["name"], "description": t["description"], "input_schema": t["inputSchema"], "handled_by": "backend"}
            for t in core.TOOLS]


def main() -> None:
    with open(os.path.join(APP, "tools.json"), "w", encoding="utf-8") as fh:
        json.dump(tools(), fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    with open(os.path.join(APP, "instructions.md"), "w", encoding="utf-8") as fh:
        fh.write(core.instructions().strip() + "\n")


if __name__ == "__main__":
    main()
