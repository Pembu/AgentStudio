# Agent Studio container image (used by render.yaml; works on any Docker host).

# ---- build the React UI ----
FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- runtime: Python for the server, Node for Claude Code and generated JS apps, git for commits ----
FROM python:3.13-slim-bookworm
COPY --from=node:22-bookworm-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:22-bookworm-slim /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && npm install -g --no-audit --no-fund @anthropic-ai/claude-code \
 && useradd --create-home --uid 1000 studio

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ backend/
COPY --from=ui /ui/dist frontend/dist
COPY docker-entrypoint.sh /usr/local/bin/

ENV PYTHONUNBUFFERED=1 \
    PORT=8765 \
    STUDIO_RUNS_DIR=/data/runs \
    STUDIO_OUTPUT_DIR=/data/generated
EXPOSE 8765
ENTRYPOINT ["docker-entrypoint.sh"]
