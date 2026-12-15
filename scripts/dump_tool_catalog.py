"""Write integrations/tool-catalog.json from the Python catalog (promptli.tools).

The TypeScript, Go and framework packages are tested against this file, so every language exposes the same
tools with the same names, descriptions and schemas. Run after changing promptli/tools.py:

    uv run python scripts/dump_tool_catalog.py
"""

from __future__ import annotations

import json
from pathlib import Path

from promptli.tools import catalog

OUT = Path(__file__).resolve().parents[1] / "integrations" / "tool-catalog.json"

if __name__ == "__main__":
    OUT.write_text(json.dumps({"tools": catalog()}, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {OUT} ({len(catalog())} tools)")
