import * as browserDemo from "./demo/api.js";

async function request(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...options.headers },
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    // FastAPI validation errors arrive as a list; show their messages, not the raw JSON.
    const detail = Array.isArray(body.detail)
      ? body.detail.map((d) => d.msg.replace(/^Value error, /, "")).join(". ")
      : body.detail;
    throw new Error(detail || `Request failed (${res.status})`);
  }
  return body;
}

const serverGetCatalog = () => request("/api/catalog");
const serverListRuns = () => request("/api/runs");
const serverGetRun = (id) => request(`/api/runs/${id}`);
const serverStartRun = (spec) => request("/api/runs", { method: "POST", body: JSON.stringify(spec) });
const serverCancelRun = (id) => request(`/api/runs/${id}/cancel`, { method: "POST" });

const FINISHED = ["done", "failed", "cancelled", "interrupted"];
export const isFinished = (status) => FINISHED.includes(status);

/** Subscribe to live snapshots of a run. Returns an unsubscribe function. */
function serverWatchRun(id, onSnapshot, onError) {
  const source = new EventSource(`/api/runs/${id}/stream`);
  source.onmessage = (e) => {
    const run = JSON.parse(e.data);
    onSnapshot(run);
    // The server ends the stream when the run finishes; close so the browser doesn't reconnect.
    if (isFinished(run.status)) source.close();
  };
  source.onerror = () => {
    if (source.readyState === EventSource.CLOSED) onError?.();
  };
  return () => source.close();
}

const serverGetInfo = () => request("/api/info");


// Built with VITE_DEMO=1 (the Vercel demo), everything is simulated in the browser instead.
const DEMO = import.meta.env.VITE_DEMO === "1";

export const getCatalog = DEMO ? browserDemo.getCatalog : serverGetCatalog;
export const listRuns = DEMO ? browserDemo.listRuns : serverListRuns;
export const getRun = DEMO ? browserDemo.getRun : serverGetRun;
export const startRun = DEMO ? browserDemo.startRun : serverStartRun;
export const cancelRun = DEMO ? browserDemo.cancelRun : serverCancelRun;
export const watchRun = DEMO ? browserDemo.watchRun : serverWatchRun;
export const getInfo = DEMO ? browserDemo.getInfo : serverGetInfo;
