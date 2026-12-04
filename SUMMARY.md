# Agent Studio: hosting work summary

Written 2026-10-08. Covers getting Agent Studio ready for Render, testing it in Docker, and adding
a public demo mode for the portfolio.

> **Status:** all changes are on disk but **not committed yet**. Run `git status` to see them.
> Tests: 28 passing (`.venv/bin/pytest -q`).

---

## 1. Decisions

| Question | Decision |
|---|---|
| How to show it in the portfolio? | **GitHub plus a free live demo on Render** with *simulated* agents |
| Password on the demo? | **No.** Visitors can use the whole UI freely |
| Real agents online? | Possible later with `render-private.yaml` (password plus your API key, paid plan) |
| How do people build real apps? | They clone the repo and run it locally with **their own Claude Code plus a Claude plan or API key** |

Why not host the real thing publicly: every build starts agents that run shell commands and spend
API credit. Without a password, anyone could run up the bill or misuse the server. With one,
recruiters can't try it.

---

## 2. Two ways to deploy

| | `render.yaml`: **public demo** | `render-private.yaml`: **real agents** |
|---|---|---|
| Agents | Simulated (`backend/demo_claude.py`) | Real Claude Code |
| Password | None | Required (`STUDIO_PASSWORD`) |
| API key | None (removed even if set) | `ANTHROPIC_API_KEY`, billed per build |
| Render plan | Free (sleeps when idle; first visit takes about 1 minute) | Starter or higher (about $7/month, for the 5 GB disk) |
| Builds at once | 5 | 1 |

### Publish the demo
1. Commit and push to GitHub (`https://github.com/Pembu/AgentStudio`).
2. Render dashboard: **New → Blueprint**, then pick the repo. It uses `render.yaml`; no secrets are needed.
3. The expected address is `https://agent-studio-demo.onrender.com`. **If Render gives a different
   name, update the 3 links in `README.md`** (search for `agent-studio-demo`).
4. Add it to the portfolio:
   > **Agent Studio**: one-click multi-agent app builder (FastAPI + React + Claude Code)
   > [Live demo](https://agent-studio-demo.onrender.com) · [GitHub](https://github.com/Pembu/AgentStudio)

### Publish the real version (optional, later)
Render: **New → Blueprint**, set the Blueprint path to `render-private.yaml`, then enter
`STUDIO_PASSWORD` and `ANTHROPIC_API_KEY`. Set a spend limit on the API key.

---

## 3. What changed

### New files
| File | Purpose |
|---|---|
| `Dockerfile` | Builds the UI, then makes an image with Python 3.13, Node 22, git and Claude Code |
| `docker-entrypoint.sh` | Demo mode: removes password and API key. Real mode: refuses to start without `STUDIO_PASSWORD`, hashes it, runs as non-root `studio` |
| `.dockerignore` | Keeps `.venv`, `node_modules`, tests, docs and so on out of the image |
| `render.yaml` | Blueprint for the free public demo |
| `render-private.yaml` | Blueprint for real agents behind a password |
| `backend/demo_claude.py` | Simulated `claude` CLI: realistic stream-json, no AI, no commands, no files |
| `backend/passwords.py` | Salted PBKDF2 password hashes (the server never holds the plain password) |
| `frontend/src/About.jsx` | "Run it yourself" page: requirements, setup commands, compatibility table |

### Changed files
| File | Change |
|---|---|
| `backend/app.py` | Password auth (HTTP Basic), public hostnames, `/healthz`, `/api/info`, build cap (429), demo mode, per-visitor build lists in the demo, pruning old demo runs |
| `backend/orchestrator.py` | `all_runs()` and `prune()` helpers |
| `backend/claude_runner.py` | Agents never get `STUDIO_PASSWORD` or `STUDIO_PASSWORD_HASH` |
| `backend/prompts.py` | Studio port read from `PORT` (Render uses 10000) |
| `frontend/src/App.jsx` | Demo banner, "Run it yourself" button, `#/about` route |
| `frontend/src/RunView.jsx` | In the demo, shows "Simulated build" instead of a folder path |
| `frontend/src/api.js` | `getInfo()` |
| `frontend/src/styles.css` | Banner, About page, compatibility table, mobile top bar |
| `tests/test_api.py` | Tests for password, hosts, health check, build cap, demo mode and the simulated agent |
| `README.md` | Live demo link, "Requirements and compatibility", two-option deploy guide, new settings, project tree |

### Environment variables
| Variable | Default | Purpose |
|---|---|---|
| `STUDIO_DEMO` | off | `1` = simulated agents, public, no password |
| `STUDIO_REPO_URL` | GitHub repo | Link in the demo banner and About page |
| `STUDIO_PASSWORD` | none | Required for real hosted use |
| `STUDIO_ALLOWED_HOSTS` | none | Extra public hostnames (Render's own is added automatically) |
| `STUDIO_MAX_ACTIVE_RUNS` | `0` (no limit) | Builds that may run at once |
| `ANTHROPIC_API_KEY` | none | Real hosted mode only |
| `DEMO_CLAUDE_SPEED` | `1` | Speeds up the simulated agents (tests use `0`) |

---

## 4. Security, and what testing found

- **Real mode needs the password on every request,** including `Host: localhost`. Before this
  fix, a request claiming to be localhost could skip it.
- **Agents could read the plain password.** They run as the same user as the server and could
  read it from `/proc/1/environ`. Fixed: the server only gets a salted hash.
- **Agents can still read `ANTHROPIC_API_KEY`** in real mode, because Claude Code needs it.
  Share the password only with trusted people.
- **Cross-site POSTs** from other websites get 403. An unknown hostname gets 403.
- **The demo has no API key at all,** so nothing can be billed. Visitors only see their own
  builds (anonymous cookie). At most 5 builds run at once, and only the last 100 are kept in memory.

### Verified in Docker (locally, Apple Silicon)
- Without a password, real mode refuses to start ✅
- Health check, 401/403 responses, cross-site block ✅
- Full build with the fake CLI: 4 agents, 4 git commits, live updates ✅
- Build history survives a container restart (volume at `/data`) ✅
- Claude Code 2.1.294 is in the image, running as non-root ✅
- Demo mode in a headless browser: build finished "Done" in about 40 s, no console errors, no
  sideways scrolling on a 390 px phone screen ✅

---

## 5. What a visitor sees when they click "Build it" (demo)

About 40 s on Sonnet; Haiku is about 40% faster.

| Time | What happens |
|---|---|
| 0–9 s | **Architect** reads the brief, writes `docs/PLAN.md` and `docs/API_CONTRACT.md`, ticks off its to-do list |
| 9–26 s | **Backend** and **Frontend builders** work in parallel. The backend hits a failing test ("expected 404, got 500") and fixes it |
| 26–40 s | **Integrator** checks both halves, fixes a field-name mismatch, writes the README and posts the final report |

- Activity matches the chosen stack (for example, Express runs `npm test`, FastAPI runs `pytest`).
- The token panel counts up live (about 600k tokens, pretend cost about $0.60). The agent tabs
  show activity, to-do lists, the instructions each agent got, and its handoff.
- The final report ends: *"This was a simulated demo build… Run Agent Studio on your own
  machine with Claude Code to build a real app."*
- Behind the scenes: one `demo_claude.py` process per agent, plus an empty project folder that
  Render's free plan wipes on restart. **Stop** works.

---

## 6. To-do

- [ ] **Commit and push** all changes (nothing is committed yet)
- [ ] Deploy the demo on Render and **check the URL**; update the README links if it differs
- [ ] Busy message in the demo: replace *"5 build(s) already running. Wait or stop one first."*
      with *"The demo is busy, try again in a minute."* (visitors can't stop other people's builds)
- [ ] Cost label in the demo: change "Cost (API list price)" to **"Simulated cost"**
- [ ] Hide the "✓ python3 installed" hints in demo mode (they describe the server, not the visitor)
- [ ] Optional: show the final report as formatted text instead of raw Markdown
- [ ] Optional: re-record `docs/images/demo.gif` from the live demo

---

## 7. Handy commands

```bash
# Run locally (real agents, your Claude login)
./start.sh                        # http://127.0.0.1:8765

# Run locally in demo mode (no tokens)
STUDIO_DEMO=1 ./start.sh

# Tests
.venv/bin/pytest -q

# Docker: build and run the demo
docker build -t agent-studio .
docker run --rm -p 10000:10000 -e PORT=10000 -e STUDIO_DEMO=1 agent-studio

# Docker: real agents behind a password
docker run --rm -p 10000:10000 -v studio-data:/data \
  -e PORT=10000 -e STUDIO_PASSWORD=change-me -e ANTHROPIC_API_KEY=sk-ant-... agent-studio

# Clean up the test container and volume from this session
docker rm -f studio-test; docker volume rm studio-data
```
