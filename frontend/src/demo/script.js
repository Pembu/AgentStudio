// What each simulated agent says and does. Mirrors backend/demo_claude.py.

const write = (path) => ["Write", path];
const edit = (path) => ["Edit", path];
const read = (path) => ["Read", path];
const bash = (command) => ["Bash", command];

/** A task list with the first `done` items finished and the next one in progress. */
const plan = (done, items) => [
  "TodoWrite",
  items.map((content, i) => ({ content, status: i < done ? "completed" : i === done ? "in_progress" : "pending" })),
];

export function script(role, project, layers) {
  const backend = layers.backend;
  const frontend = layers.frontend;
  const database = layers.database;
  const python = ["python", "fastapi", "django", "flask"].some((w) => backend.toLowerCase().includes(w));
  const test = python ? "pytest -q" : "npm test";
  const install = python ? "python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" : "npm install";
  const server = python ? "backend/main.py" : "backend/src/server.js";

  if (role === "architect") {
    const items = ["Read the brief", "Choose the data model", "Write docs/PLAN.md", "Write docs/API_CONTRACT.md"];
    return {
      steps: [
        { say: `I'll plan ${project}: ${backend} + ${frontend}, storing data in ${database}.`, tools: [plan(0, items)] },
        { tools: [["Glob", "**/*"]], pause: 0.8 },
        { say: "The folder is empty, so this is a fresh project. Designing the data model and the REST API.", tools: [plan(1, items)] },
        { tools: [write("docs/PLAN.md"), plan(2, items)], pause: 2.2 },
        { tools: [write("docs/API_CONTRACT.md"), plan(3, items)], pause: 2.2 },
        { tools: [plan(4, items)], pause: 0.6 },
      ],
      handoff: "## Plan ready\n- **docs/PLAN.md**: features, folder layout (backend/ and frontend/), how to run\n" +
        "- **docs/API_CONTRACT.md**: 5 JSON endpoints under `/api`, error format, CORS for the dev server\n" +
        `- Data lives in ${database}; the backend owns the schema.\n` +
        "Backend and frontend builders can start in parallel; follow the contract exactly.",
    };
  }

  if (role === "backend") {
    const items = ["Scaffold the project", "Data layer", "API endpoints", "Tests", "Run the tests"];
    return {
      steps: [
        { say: `Reading the plan and contract, then building the ${backend} API.`, tools: [read("docs/PLAN.md"), read("docs/API_CONTRACT.md"), plan(0, items)] },
        { tools: [write(python ? "backend/requirements.txt" : "backend/package.json"), bash(`cd backend && ${install}`)], pause: 2.5 },
        { tools: [write(python ? "backend/db.py" : "backend/src/db.js"), plan(1, items)], pause: 2 },
        { tools: [write(server), plan(2, items)], pause: 2.5 },
        { tools: [write(python ? "backend/tests/test_api.py" : "backend/test/api.test.js"), plan(3, items)], pause: 2 },
        { tools: [bash(`cd backend && ${test}`), plan(4, items)], pause: 2.5, error: "1 failed, 7 passed: test_delete_missing_item expected 404, got 500" },
        { say: "Deleting a missing item crashed instead of returning 404. Fixing the handler.", tools: [edit(server)] },
        { tools: [bash(`cd backend && ${test}`)], pause: 2 },
        { say: "All 8 tests pass.", tools: [plan(5, items)], pause: 0.6 },
      ],
      handoff: `## Backend done (${backend})\n- All endpoints in docs/API_CONTRACT.md implemented, data in ${database}\n` +
        `- 8 tests pass (\`cd backend && ${test}\`)\n- Runs on port 8000; CORS allows the frontend dev server`,
    };
  }

  if (role === "frontend") {
    const items = ["Scaffold the app", "API client", "Main screens", "Styling", "Production build"];
    return {
      steps: [
        { say: `Reading the contract, then building the ${frontend} UI.`, tools: [read("docs/API_CONTRACT.md"), plan(0, items)] },
        { tools: [bash("npm create vite@latest frontend -- --template react"), bash("cd frontend && npm install")], pause: 3 },
        { tools: [write("frontend/src/api.js"), plan(1, items)], pause: 1.8 },
        { tools: [write("frontend/src/App.jsx"), write("frontend/src/components/ItemList.jsx"), plan(2, items)], pause: 2.8 },
        { tools: [write("frontend/src/styles.css"), plan(3, items)], pause: 1.8 },
        { tools: [bash("cd frontend && npm run build"), plan(4, items)], pause: 2.2 },
        { say: "The production build succeeds with no warnings.", tools: [plan(5, items)], pause: 0.6 },
      ],
      handoff: `## Frontend done (${frontend})\n- Screens for every feature in the plan, loading and error states\n` +
        "- All calls go through src/api.js to `/api` (Vite proxies to port 8000)\n- `npm run build` passes",
    };
  }

  const items = ["Start backend and frontend", "Check every endpoint", "Fix mismatches", "Write README"];
  const start = python ? ".venv/bin/uvicorn main:app --port 8000" : "node src/server.js";
  return {
    steps: [
      { say: "Checking the two halves work together.", tools: [plan(0, items)] },
      { tools: [bash(`cd backend && ${start} &`), bash("cd frontend && npm run build")], pause: 2.5 },
      { tools: [bash("curl -s localhost:8000/api/items"), plan(1, items)], pause: 1.8 },
      { say: "The frontend sends `done` but the contract says `completed`. Aligning it with the contract.", tools: [edit("frontend/src/api.js"), plan(2, items)], pause: 2 },
      { tools: [bash(`cd backend && ${test}`), bash("cd frontend && npm run build")], pause: 2.2 },
      { tools: [write("README.md"), plan(3, items)], pause: 1.8 },
      { say: "Everything works end to end.", tools: [plan(4, items)], pause: 0.6 },
    ],
    handoff: `## ${project} is ready ✅\n**Stack:** ${backend} · ${frontend} · ${database}\n\n` +
      "**Checked:** all backend tests pass, the frontend builds, every endpoint answers as the contract says.\n" +
      "**Fixed:** one field-name mismatch between frontend and backend.\n\n**Run it:** see README.md.\n\n" +
      "_This was a simulated demo build, so no files were written. Run Agent Studio on your own machine " +
      "with Claude Code to build a real app._",
  };
}
