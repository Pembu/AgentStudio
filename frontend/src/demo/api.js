// Browser-only demo backend (used when built with VITE_DEMO=1, e.g. on Vercel).
// Same functions as ../api.js, but builds are simulated here: no server, no AI, nothing billed.
// Mirrors backend/orchestrator.py and backend/demo_claude.py.
import data from "./data.json";
import { script } from "./script.js";

const REPO_URL = "https://github.com/Pembu/AgentStudio";
const STORE = "agent-studio-demo-runs";
const KEEP_RUNS = 20;
const MAX_ACTIVITY = 150;
const FINISHED = ["done", "failed", "cancelled", "interrupted"];
const USAGE_KEYS = ["input", "output", "cache_read", "cache_write", "total", "cost_usd", "api_calls", "turns"];
// $ per million tokens: input, output, cache read, cache write
const MODELS = {
  opus: ["claude-opus-5-5", [5, 25, 0.5, 6.25]],
  sonnet: ["claude-sonnet-5-5", [3, 15, 0.3, 3.75]],
  haiku: ["claude-haiku-5-5", [1, 5, 0.1, 1.25]],
};

const now = () => Date.now() / 1000;
const between = (low, high) => Math.floor(low + Math.random() * (high - low + 1));
const sleep = (seconds) => new Promise((resolve) => setTimeout(resolve, seconds * 1000));
const copy = (value) => JSON.parse(JSON.stringify(value));

// ---- storage: builds are kept in this browser only ----

function load() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORE)) ?? [];
    // A build that was still running when the page closed can't be resumed.
    return new Map(saved.map((r) => [r.id, FINISHED.includes(r.status) ? r : { ...r, status: "interrupted" }]));
  } catch {
    return new Map();
  }
}

const runs = load();
const listeners = new Map(); // run id -> Set of callbacks

const newestFirst = () => [...runs.values()].sort((a, b) => b.created_at - a.created_at);

function save() {
  try {
    localStorage.setItem(STORE, JSON.stringify(newestFirst().slice(0, KEEP_RUNS)));
  } catch {
    // Storage blocked or full: history just won't survive a reload.
  }
}

function totals(run) {
  return Object.fromEntries(USAGE_KEYS.map((k) => [k, run.agents.reduce((sum, a) => sum + a.usage[k], 0)]));
}

function touch(run) {
  run.totals = totals(run);
  run.version += 1;
  listeners.get(run.id)?.forEach((send) => send(copy(run)));
}

function note(run, text, kind = "info") {
  run.log.push({ t: now(), kind, text });
  touch(run);
}

// ---- the simulated build ----

const emptyUsage = () => ({
  input: 0, output: 0, cache_read: 0, cache_write: 0, context: 0, context_window: 0,
  cost_usd: 0, turns: 0, api_calls: 0, total: 0,
});

function describeLayer(options, choice, custom) {
  if (choice === "none") return "none (do not build this part)";
  if (choice === "custom") return custom.trim();
  const o = options.find((x) => x.id === choice);
  return o.language ? `${o.label} (${o.language})` : o.label;
}

function brief(spec, layers) {
  const lines = [
    `Project name: ${spec.name}`,
    `What to build: ${spec.idea}`,
    `Backend: ${layers.backend}`,
    `Frontend: ${layers.frontend}`,
    `Database: ${layers.database}`,
  ];
  if (spec.notes) lines.push(`Extra requirements: ${spec.notes}`);
  return lines.join("\n");
}

function agentPrompt(title, projectBrief, handoffs) {
  return [
    `# Project brief\n${projectBrief}`,
    ...handoffs.map(([from, text]) => `# Handoff from the ${from}\n${text}`),
    `# Your job\nDo your part as the ${title}, then write your HANDOFF.`,
  ].join("\n\n");
}

const toolText = ([name, arg]) =>
  name === "Bash" ? `$ ${arg}` : name === "TodoWrite" ? "Updated its task list" : `${name} ${arg}`;

async function runAgent(run, agent) {
  const [model, price] = MODELS[run.spec.model] ?? MODELS.sonnet;
  const speed = run.spec.model === "haiku" ? 0.6 : 1;
  const { steps, handoff } = script(agent.role, run.spec.name, run.layers);
  const usage = agent.usage;
  let context = between(9000, 11000); // system prompt + project brief
  agent.model = model;

  for (const { say, tools = [], pause = 1.4, error } of steps) {
    await sleep(pause * speed * (0.7 + Math.random() * 0.6));
    if (run.status !== "running") return;

    const written = between(150, 900);
    const cached = between(800, 3500);
    const fresh = between(3, 40);
    usage.input += fresh;
    usage.output += written;
    usage.cache_read += context;
    usage.cache_write += cached;
    usage.context = fresh + context + cached;
    usage.api_calls += 1;
    usage.total = usage.input + usage.output + usage.cache_read + usage.cache_write;
    context += cached + written;

    const lines = say ? [{ kind: "say", text: say }] : [];
    for (const tool of tools) {
      lines.push({ kind: "tool", tool: tool[0], text: toolText(tool) });
      if (tool[0] === "TodoWrite") agent.todos = tool[1];
    }
    if (error) lines.push({ kind: "error", text: error });
    agent.activity = [...agent.activity, ...lines.map((l) => ({ t: now(), ...l }))].slice(-MAX_ACTIVITY);
    touch(run);
  }

  const cost = [usage.input, usage.output, usage.cache_read, usage.cache_write]
    .reduce((sum, count, i) => sum + count * price[i], 0) / 1e6;
  usage.cost_usd = Math.round(cost * 1e4) / 1e4;
  usage.turns = usage.api_calls;
  usage.context_window = 200000;
  agent.handoff = handoff;
}

async function execute(run) {
  run.status = "running";
  run.started_at = now();
  note(run, "Simulated build started");
  const projectBrief = brief(run.spec, run.layers);
  const finished = {};

  // Agents are listed in dependency order, so each one's dependencies already have a promise.
  for (const agent of run.agents) {
    finished[agent.role] = (async () => {
      await Promise.all(agent.depends_on.map((d) => finished[d]));
      if (run.status !== "running") return;

      const from = agent.depends_on.map((d) => run.agents.find((a) => a.role === d));
      agent.prompt = agentPrompt(agent.title, projectBrief, from.map((a) => [a.title, a.handoff]));
      agent.status = "running";
      agent.started_at = now();
      note(run, `${agent.title} started` +
        (from.length ? ` with handoffs from ${from.map((a) => a.title).join(", ")}` : ""));

      await runAgent(run, agent);
      if (run.status !== "running") return;

      agent.status = "done";
      agent.ended_at = now();
      note(run, `${agent.title} done`, "done");
      const to = run.agents.filter((a) => a.depends_on.includes(agent.role)).map((a) => a.title);
      if (to.length) {
        run.handoffs.push({ from: agent.title, to, text: agent.handoff, t: now() });
        note(run, `Handoff: ${agent.title} → ${to.join(", ")}`, "handoff");
      }
      save();
    })();
  }

  await Promise.all(Object.values(finished));
  if (run.status !== "running") return; // stopped
  run.status = "done";
  run.ended_at = now();
  note(run, "Build done", "done");
  save();
}

// ---- the same functions as the real API ----

function find(id) {
  const run = runs.get(id);
  if (!run) throw new Error("Run not found");
  return run;
}

function validate(spec) {
  if (!/^[A-Za-z0-9][A-Za-z0-9 _.-]*$/.test(spec.name)) {
    throw new Error("Project name must start with a letter or number and use only letters, numbers, spaces, . _ -");
  }
  if (spec.idea.length < 10) throw new Error("Describe the app in at least 10 characters");
  for (const layer of ["backend", "frontend", "database"]) {
    if (spec[layer] === "custom" && !spec[`${layer}_custom`].trim()) throw new Error(`Describe your custom ${layer}`);
  }
  if (spec.backend === "none" && spec.frontend === "none") throw new Error("Choose at least a backend or a frontend");
}

export const getInfo = async () => ({ demo: true, repo_url: REPO_URL });
export const getCatalog = async () => data.catalog;

export const listRuns = async () =>
  newestFirst().map((r) => ({
    id: r.id, name: r.spec.name, idea: r.spec.idea, layers: r.layers, status: r.status,
    created_at: r.created_at, total_tokens: r.totals.total, cost_usd: r.totals.cost_usd,
  }));

export const getRun = async (id) => copy(find(id));

export async function startRun(spec) {
  validate(spec);
  const { backends, frontends, databases } = data.catalog;
  const skip = ["backend", "frontend"].filter((layer) => spec[layer] === "none");
  const run = {
    id: `${Date.now().toString(36)}-${between(0, 0xffffff).toString(16)}`,
    spec: { ...spec },
    layers: {
      backend: describeLayer(backends, spec.backend, spec.backend_custom),
      frontend: describeLayer(frontends, spec.frontend, spec.frontend_custom),
      database: describeLayer(databases, spec.database, spec.database_custom),
    },
    project_dir: "",
    status: "queued",
    error: "",
    created_at: now(),
    started_at: null,
    ended_at: null,
    agents: data.agents.filter((a) => !skip.includes(a.role)).map((a) => ({
      ...a,
      depends_on: a.depends_on.filter((d) => !skip.includes(d)),
      status: "waiting", model: "", prompt: "", handoff: "", error: "",
      activity: [], todos: [], usage: emptyUsage(), started_at: null, ended_at: null,
    })),
    handoffs: [],
    log: [],
    version: 0,
  };
  run.totals = totals(run);
  runs.set(run.id, run);
  execute(run);
  save();
  return copy(run);
}

export async function cancelRun(id) {
  const run = find(id);
  if (!FINISHED.includes(run.status)) {
    run.status = "cancelled";
    run.ended_at = now();
    for (const agent of run.agents) {
      if (agent.status === "running") Object.assign(agent, { status: "cancelled", error: "Stopped by you", ended_at: now() });
      else if (agent.status === "waiting") agent.status = "cancelled";
    }
    note(run, "Build cancelled", "error");
    save();
  }
  return copy(run);
}

export function watchRun(id, onSnapshot) {
  const set = listeners.get(id) ?? new Set();
  listeners.set(id, set.add(onSnapshot));
  const run = runs.get(id);
  if (run) onSnapshot(copy(run));
  return () => set.delete(onSnapshot);
}
