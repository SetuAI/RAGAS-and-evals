// =============================================================================
// client.js — every call the UI makes to the FastAPI backend
// =============================================================================
// One function per endpoint, so components never build URLs themselves.
// BASE is "" by default → requests go to /api/... and Vite's proxy forwards
// them to http://localhost:8000.

const BASE = import.meta.env.VITE_API_URL || "";

async function request(path, options = {}) {
  const response = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    // FastAPI puts the reason in {"detail": ...}; show that instead of "500".
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* body was not JSON; keep the status text */
    }
    throw new Error(detail);
  }
  return response.json();
}

export const api = {
  health: () => request("/api/health"),

  funds: () => request("/api/funds"),
  fund: (id) => request(`/api/funds/${id}`),
  fundChunks: (id) => request(`/api/funds/${id}/chunks`),
  fundPdfUrl: (id) => `${BASE}/api/funds/${id}/pdf`,

  evalSets: () => request("/api/eval/sets"),
  golden: (set) => request(`/api/eval/${set}/golden`),
  evalSummary: (set) => request(`/api/eval/${set}/summary`),
  evalQuestions: (set) => request(`/api/eval/${set}/questions`),
  runEval: (step, set) => request("/api/eval/run", { method: "POST", body: JSON.stringify({ step, set }) }),
  job: (id) => request(`/api/eval/jobs/${id}`),
};

// -----------------------------------------------------------------------------
// askStream — POST a question and receive one event per graph node
// -----------------------------------------------------------------------------
// The backend answers with Server-Sent Events: blocks of text like
//
//     event: node
//     data: {"node": "retriever", "elapsed_ms": 812, ...}
//     (blank line)
//
// The browser's EventSource only supports GET, so we read the POST response
// body ourselves, split it on blank lines, and call onEvent(name, data) for each.

export async function askStream(question, compareNaive, onEvent, signal) {
  const response = await fetch(`${BASE}/api/ask/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, compare_naive: compareNaive }),
    signal, // lets the UI cancel a running question
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = Array.isArray(body.detail) ? body.detail[0]?.msg : body.detail;
    throw new Error(detail || `${response.status} ${response.statusText}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = ""; // text received but not yet a complete event

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let boundary;
    while ((boundary = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, boundary); // one complete event
      buffer = buffer.slice(boundary + 2);
      let name = "message";
      let data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event: ")) name = line.slice(7);
        else if (line.startsWith("data: ")) data += line.slice(6);
      }
      if (data) onEvent(name, JSON.parse(data));
    }
  }
}
