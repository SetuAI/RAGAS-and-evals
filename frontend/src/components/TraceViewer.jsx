// =============================================================================
// TraceViewer — the graph, drawn live as each node finishes
// =============================================================================
// Six steps left to right. Each step is "pending", "active" (pulsing),
// "done", "skipped" (the expander, for a clear question) or "error".
// The retriever step shows one lane per parallel run: 1 lane for a clear
// question, 4 lanes for an ambiguous one — the fan-out made visible.
//
// `trace` is built in AskPage from the streamed events:
//   { nodes: {name: {status, ms, data}}, runs: [{query, count, ms}], expected }

export const STEPS = [
  { id: "ambiguity_checker", title: "Ambiguity check", sub: "LLM" },
  { id: "query_expander", title: "Query expansion", sub: "LLM" },
  { id: "retriever", title: "Retrieve", sub: "Chroma · top 10" },
  { id: "deduplicator", title: "Deduplicate", sub: "by chunk ID" },
  { id: "reranker", title: "Rerank", sub: "bge cross-encoder" },
  { id: "generator", title: "Generate", sub: "LLM · cited" },
];

function seconds(ms) {
  return ms === undefined ? "" : `${(ms / 1000).toFixed(1)}s`;
}

function StepDetail({ id, node, trace }) {
  // The one-line summary under each step's title.
  const d = node?.data;
  if (node?.status === "skipped") return <span className="muted">skipped — clear question</span>;
  if (!d) return null;
  switch (id) {
    case "ambiguity_checker":
      return <b className={d.is_ambiguous ? "t-warn" : "t-good"}>{d.is_ambiguous ? "Ambiguous" : "Clear"}</b>;
    case "query_expander":
      return <span>{d.queries?.length} queries</span>;
    case "deduplicator":
      return (
        <span className="mono">
          {trace.runs.reduce((n, r) => n + r.count, 0)} → {d.count}
        </span>
      );
    case "reranker":
      return d.chunks?.[0] ? (
        <span className="mono">
          #1 {d.chunks[0].label} <span className="muted">{d.chunks[0].rerank_score?.toFixed(2)}</span>
        </span>
      ) : (
        <span className="muted">no chunks</span>
      );
    case "generator":
      return d.citations?.length ? (
        <span>{d.citations.length} citation{d.citations.length > 1 ? "s" : ""}</span>
      ) : (
        <span className="t-warn">no citations</span>
      );
    default:
      return null;
  }
}

function RetrieverLanes({ trace }) {
  // One bar per expected retriever run; each fills when its event arrives.
  const lanes = trace.expected ?? 1;
  return (
    <div className="lanes">
      {Array.from({ length: lanes }, (_, i) => {
        const run = trace.runs[i];
        return (
          <div key={i} className={`lane ${run ? "lane-done" : ""}`} title={run ? `"${run.query}" → ${run.count} chunks` : "waiting…"}>
            <span className="lane-fill" />
            <span className="lane-text mono">{run ? `${run.count}` : "·"}</span>
          </div>
        );
      })}
    </div>
  );
}

export default function TraceViewer({ trace }) {
  const totalRetrieved = trace.runs.reduce((n, r) => n + r.count, 0);
  const unique = trace.nodes.deduplicator?.data?.count;
  const top = trace.nodes.reranker?.data?.chunks?.length;

  return (
    <section className="card trace">
      <div className="card-head">
        <h3>Pipeline trace</h3>
        <span className="muted">live, one event per node</span>
      </div>

      <ol className="steps">
        {STEPS.map((step, index) => {
          const node = trace.nodes[step.id];
          const status = node?.status ?? "pending";
          return (
            <li key={step.id} className={`step step-${status}`}>
              <div className="step-index">{index + 1}</div>
              <div className="step-body">
                <div className="step-title">{step.title}</div>
                <div className="step-sub">{step.sub}</div>
                {step.id === "retriever" && status !== "pending" ? (
                  <RetrieverLanes trace={trace} />
                ) : (
                  <div className="step-detail">
                    <StepDetail id={step.id} node={node} trace={trace} />
                  </div>
                )}
              </div>
              <div className="step-time mono">{seconds(node?.ms)}</div>
            </li>
          );
        })}
      </ol>

      {/* The funnel: how many chunks survive each stage. */}
      {totalRetrieved > 0 && (
        <div className="funnel">
          <div className="funnel-stage">
            <b>{totalRetrieved}</b> retrieved
            <span className="muted"> ({trace.runs.length} × 10)</span>
          </div>
          <span className="funnel-arrow">→</span>
          <div className="funnel-stage">
            <b>{unique ?? "…"}</b> unique
          </div>
          <span className="funnel-arrow">→</span>
          <div className="funnel-stage funnel-final">
            <b>{top ?? "…"}</b> sent to the LLM
          </div>
        </div>
      )}

      {/* Expanded queries, with how many chunks each one found. */}
      {trace.nodes.query_expander?.data?.queries && (
        <ul className="queries">
          {trace.nodes.query_expander.data.queries.map((q, i) => {
            const run = trace.runs.find((r) => r.query === q);
            return (
              <li key={i}>
                <span className="q-num mono">Q{i + 1}</span>
                <span className="q-text">{q}</span>
                <span className="q-count mono muted">{run ? `${run.count} chunks · ${seconds(run.ms)}` : "searching…"}</span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
