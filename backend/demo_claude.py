#!/usr/bin/env python3
"""Simulated `claude` CLI for the public demo (STUDIO_DEMO=1).

It speaks the same stream-json as the real CLI, so the whole UI works (pipeline, activity,
todo lists, token counts, handoffs), but it calls no model, runs no commands and writes no
files. Each agent plays a short script based on the stack picked in the form.
"""
import json
import os
import random
import re
import sys
import time

args = sys.argv[1:]
system_prompt = args[args.index("--append-system-prompt") + 1]
model_arg = args[args.index("--model") + 1] if "--model" in args else ""
role = next(r for r in ("ARCHITECT", "BACKEND BUILDER", "FRONTEND BUILDER", "INTEGRATOR")
            if f"You are the {r}" in system_prompt).split()[0].lower()
prompt = sys.stdin.read()


def field(name: str, default: str) -> str:
    match = re.search(rf"^{name}: (.+)$", prompt, re.M)
    return match.group(1).strip() if match else default


project = field("Project name", "App")
backend = field("Backend", "FastAPI")
frontend = field("Frontend", "React (Vite)")
database = field("Database", "SQLite")
is_python = any(w in backend.lower() for w in ("python", "fastapi", "django", "flask"))
model = {"opus": "claude-opus-5-5", "haiku": "claude-haiku-5-5"}.get(model_arg, "claude-sonnet-5-5")
# $ per million tokens: input, output, cache read, cache write
price = {"claude-opus-5-5": (5, 25, 0.5, 6.25), "claude-haiku-5-5": (1, 5, 0.1, 1.25)}.get(model, (3, 15, 0.3, 3.75))
speed = (0.6 if model == "claude-haiku-5-5" else 1.0) * float(os.environ.get("DEMO_CLAUDE_SPEED", "1"))

totals = {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
context = 9000 + random.randint(0, 2000)  # system prompt + project brief
calls = 0


def out(obj: dict) -> None:
    print(json.dumps(obj), flush=True)


def step(say: str = "", tools: tuple = (), pause: float = 1.4, error: str = "") -> None:
    """One simulated API call: the agent says something and/or calls tools."""
    global context, calls
    time.sleep(pause * speed * random.uniform(0.7, 1.3))
    calls += 1
    written = random.randint(150, 900)
    usage = {"input_tokens": random.randint(3, 40), "output_tokens": written,
             "cache_read_input_tokens": context, "cache_creation_input_tokens": random.randint(800, 3500)}
    context += usage["cache_creation_input_tokens"] + written
    for key, value in usage.items():
        totals[key] += value
    content = [{"type": "text", "text": say}] if say else []
    content += [{"type": "tool_use", "id": f"t{calls}{i}", "name": name, "input": data}
                for i, (name, data) in enumerate(tools)]
    out({"type": "assistant", "parent_tool_use_id": None,
         "message": {"id": f"msg_{role}_{calls}", "model": model, "usage": usage, "content": content}})
    if error:
        out({"type": "user", "message": {"content": [{"type": "tool_result", "is_error": True, "content": error}]}})


def write(path: str):
    return ("Write", {"file_path": path})


def edit(path: str):
    return ("Edit", {"file_path": path})


def bash(cmd: str):
    return ("Bash", {"command": cmd})


def todos(*items: tuple[str, str]):
    return ("TodoWrite", {"todos": [{"content": c, "status": s} for c, s in items]})


def plan(done: int, items: list[str]):
    """A todo list with the first `done` items finished and the next one in progress."""
    return todos(*[(c, "completed" if i < done else "in_progress" if i == done else "pending")
                   for i, c in enumerate(items)])


be = "backend"
api_test = "pytest -q" if is_python else "npm test"
install = "python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" if is_python else "npm install"

if role == "architect":
    items = ["Read the brief", "Choose the data model", "Write docs/PLAN.md", "Write docs/API_CONTRACT.md"]
    step(f"I'll plan {project}: {backend} + {frontend}, storing data in {database}.", [plan(0, items)])
    step("", [("Glob", {"pattern": "**/*"})], pause=0.8)
    step("The folder is empty, so this is a fresh project. Designing the data model and the REST API.",
         [plan(1, items)])
    step("", [write("docs/PLAN.md"), plan(2, items)], pause=2.2)
    step("", [write("docs/API_CONTRACT.md"), plan(3, items)], pause=2.2)
    step("", [plan(4, items)], pause=0.6)
    handoff = (f"## Plan ready\n- **docs/PLAN.md**: features, folder layout ({be}/ and frontend/), how to run\n"
               f"- **docs/API_CONTRACT.md**: 5 JSON endpoints under `/api`, error format, CORS for the dev server\n"
               f"- Data lives in {database}; the backend owns the schema.\n"
               "Backend and frontend builders can start in parallel; follow the contract exactly.")

elif role == "backend":
    items = ["Scaffold the project", "Data layer", "API endpoints", "Tests", "Run the tests"]
    step(f"Reading the plan and contract, then building the {backend} API.",
         [("Read", {"file_path": "docs/PLAN.md"}), ("Read", {"file_path": "docs/API_CONTRACT.md"}), plan(0, items)])
    step("", [write(f"{be}/requirements.txt" if is_python else f"{be}/package.json"), bash(f"cd {be} && {install}")],
         pause=2.5)
    step("", [write(f"{be}/db.py" if is_python else f"{be}/src/db.js"), plan(1, items)], pause=2)
    step("", [write(f"{be}/main.py" if is_python else f"{be}/src/server.js"), plan(2, items)], pause=2.5)
    step("", [write(f"{be}/tests/test_api.py" if is_python else f"{be}/test/api.test.js"), plan(3, items)], pause=2)
    step("", [bash(f"cd {be} && {api_test}"), plan(4, items)], pause=2.5,
         error="1 failed, 7 passed: test_delete_missing_item expected 404, got 500")
    step("Deleting a missing item crashed instead of returning 404. Fixing the handler.",
         [edit(f"{be}/main.py" if is_python else f"{be}/src/server.js")])
    step("", [bash(f"cd {be} && {api_test}")], pause=2)
    step("All 8 tests pass.", [plan(5, items)], pause=0.6)
    handoff = (f"## Backend done ({backend})\n- All endpoints in docs/API_CONTRACT.md implemented, data in {database}\n"
               f"- 8 tests pass (`cd {be} && {api_test}`)\n- Runs on port 8000; CORS allows the frontend dev server")

elif role == "frontend":
    items = ["Scaffold the app", "API client", "Main screens", "Styling", "Production build"]
    step(f"Reading the contract, then building the {frontend} UI.",
         [("Read", {"file_path": "docs/API_CONTRACT.md"}), plan(0, items)])
    step("", [bash("npm create vite@latest frontend -- --template react"), bash("cd frontend && npm install")],
         pause=3)
    step("", [write("frontend/src/api.js"), plan(1, items)], pause=1.8)
    step("", [write("frontend/src/App.jsx"), write("frontend/src/components/ItemList.jsx"), plan(2, items)],
         pause=2.8)
    step("", [write("frontend/src/styles.css"), plan(3, items)], pause=1.8)
    step("", [bash("cd frontend && npm run build"), plan(4, items)], pause=2.2)
    step("The production build succeeds with no warnings.", [plan(5, items)], pause=0.6)
    handoff = (f"## Frontend done ({frontend})\n- Screens for every feature in the plan, loading and error states\n"
               "- All calls go through src/api.js to `/api` (Vite proxies to port 8000)\n- `npm run build` passes")

else:  # integrator
    items = ["Start backend and frontend", "Check every endpoint", "Fix mismatches", "Write README"]
    step("Checking the two halves work together.", [plan(0, items)])
    step("", [bash(f"cd {be} && {'.venv/bin/uvicorn main:app --port 8000' if is_python else 'node src/server.js'} &"),
              bash("cd frontend && npm run build")], pause=2.5)
    step("", [bash("curl -s localhost:8000/api/items"), plan(1, items)], pause=1.8)
    step("The frontend sends `done` but the contract says `completed`. Aligning it with the contract.",
         [edit("frontend/src/api.js"), plan(2, items)], pause=2)
    step("", [bash(f"cd {be} && {api_test}"), bash("cd frontend && npm run build")], pause=2.2)
    step("", [write("README.md"), plan(3, items)], pause=1.8)
    step("Everything works end to end.", [plan(4, items)], pause=0.6)
    handoff = (f"## {project} is ready ✅\n**Stack:** {backend} · {frontend} · {database}\n\n"
               "**Checked:** all backend tests pass, the frontend builds, every endpoint answers as the "
               "contract says.\n**Fixed:** one field-name mismatch between frontend and backend.\n\n"
               "**Run it:** see README.md.\n\n"
               "_This was a simulated demo build, so no files were written. Run Agent Studio on your own "
               "machine with Claude Code to build a real app._")

cost = sum(totals[k] * p for k, p in zip(totals, price)) / 1_000_000
out({
    "type": "result", "subtype": "success", "is_error": False, "result": handoff,
    "total_cost_usd": round(cost, 4), "num_turns": calls,
    "modelUsage": {model: {"inputTokens": totals["input_tokens"], "outputTokens": totals["output_tokens"],
                           "cacheReadInputTokens": totals["cache_read_input_tokens"],
                           "cacheCreationInputTokens": totals["cache_creation_input_tokens"],
                           "contextWindow": 200000}},
})
