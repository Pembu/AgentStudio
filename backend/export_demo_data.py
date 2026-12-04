"""Write the data the browser-only demo (Vercel) shares with the server.

Run after changing stacks.py or the agent titles in prompts.py:
    python backend/export_demo_data.py
"""
import json
from pathlib import Path

import orchestrator
import prompts
import stacks

TARGET = Path(__file__).resolve().parent.parent / "frontend" / "src" / "demo" / "data.json"


def data() -> dict:
    catalog = {"backends": stacks.BACKENDS, "frontends": stacks.FRONTENDS,
               "databases": stacks.DATABASES, "models": stacks.MODELS}
    # Nothing is really built in the demo, so every toolchain counts as present.
    catalog["toolchains"] = {tool: True for tool in stacks._VERSION_CMD}
    agents = [{"role": role, "depends_on": deps, "title": prompts.ROLES[role]["title"],
               "summary": prompts.ROLES[role]["summary"]} for role, deps in orchestrator.PIPELINE]
    return {"catalog": catalog, "agents": agents}


if __name__ == "__main__":
    TARGET.write_text(json.dumps(data(), indent=1) + "\n")
    print(f"Wrote {TARGET}")
