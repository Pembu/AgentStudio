#!/bin/sh
# Prepare the data folders (a mounted disk starts out owned by root), then run the server
# as the unprivileged `studio` user so agents never run as root.
set -e

if [ "$STUDIO_DEMO" = "1" ]; then
  # Public demo: agents are simulated, so no password, and no API key is needed or wanted.
  unset STUDIO_PASSWORD ANTHROPIC_API_KEY
  echo "Demo mode: agents are simulated."
else
  if [ -z "$STUDIO_PASSWORD" ]; then
    echo "STUDIO_PASSWORD is not set. Refusing to start: agents run commands on this server." >&2
    echo "For a public demo with simulated agents, set STUDIO_DEMO=1 instead." >&2
    exit 1
  fi
  if [ -z "$ANTHROPIC_API_KEY" ]; then
    echo "Warning: ANTHROPIC_API_KEY is not set, so builds will fail to start agents." >&2
  fi
fi

mkdir -p "$STUDIO_RUNS_DIR" "$STUDIO_OUTPUT_DIR"
chown studio:studio "$STUDIO_RUNS_DIR" "$STUDIO_OUTPUT_DIR"

cd /app/backend
# Pass the server only a hash of the password: agents run as the same user and could read its environment.
STUDIO_PASSWORD_HASH=$([ -n "$STUDIO_PASSWORD" ] && python -m passwords || true)
exec setpriv --reuid=studio --regid=studio --init-groups \
  env -u STUDIO_PASSWORD STUDIO_PASSWORD_HASH="$STUDIO_PASSWORD_HASH" HOME=/home/studio \
  uvicorn app:app --host 0.0.0.0 --port "${PORT:-8765}" --proxy-headers --forwarded-allow-ips='*'
