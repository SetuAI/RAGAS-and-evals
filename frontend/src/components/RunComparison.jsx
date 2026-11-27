// =============================================================================
// RunComparison — naive RAG vs our pipeline, one card per metric
// =============================================================================
// Each card shows two bars (naive in grey, pipeline in the accent colour) and
// the change. A group whose script has not run yet says which step to run.
// The three groups map to the three eval scripts:
//   Retrieval  ← eval/retrieval_metrics.py   (no LLM)
//   Our judges ← eval/custom_judges.py        (hand-written LLM judges)
//   RAGAS      ← eval/run_ragas.py            (the library's judges)

const GROUPS = [
  {
    key: "retrieval",
    title: "Retrieval",
    note: "labels of the 5 chunks vs the golden labels · no LLM",
    step: "F2 · retrieval_metrics",
    metrics: [
      ["precision", "Precision@5", "share of the 5 chunks that are relevant"],
      ["recall", "Recall@5", "share of relevant chunks that were found"],
      ["f1", "F1@5", "balance of the two"],
    ],
  },
  {
    key: "custom_judges",
    title: "Our judges",
    note: "hand-written LLM-as-judge prompts",
    step: "F3 · custom_judges",
    metrics: [
      ["groundedness", "Groundedness", "claims supported by the chunks"],
      ["completeness", "Completeness", "reference facts present in the answer"],
      ["answer_relevance", "Answer relevance", "does it answer the question asked"],
    ],
  },
  {
    key: "ragas",
    title: "RAGAS",
    note: "the library's metrics on the same answers",
    step: "F4 · run_ragas",
    metrics: [
      ["faithfulness", "Faithfulness", "≈ our groundedness"],
      ["answer_relevancy", "Answer relevancy", "≈ our answer relevance"],
      ["context_precision", "Context precision", "useful chunks ranked first"],
      ["context_recall", "Context recall", "reference covered by the chunks"],
    ],
  },
];

function fmt(v) {
  return v == null ? "—" : v.toFixed(2);
}

function MetricCard({ label, hint, naive, pipeline }) {
  const delta = naive != null && pipeline != null ? pipeline - naive : null;
  return (
    <div className="metric">
      <div className="metric-head">
        <span className="metric-label">{label}</span>
        {delta != null && (
          <span className={`delta ${delta > 0.005 ? "delta-up" : delta < -0.005 ? "delta-down" : ""}`}>
            {delta > 0 ? "+" : ""}
            {delta.toFixed(2)}
          </span>
        )}
      </div>
      <div className="metric-bars">
        <div className="mbar">
          <span className="mbar-name">naive</span>
          <span className="mbar-track">
            <span className="mbar-fill mbar-naive" style={{ width: `${(naive ?? 0) * 100}%` }} />
          </span>
          <span className="mono">{fmt(naive)}</span>
        </div>
        <div className="mbar">
          <span className="mbar-name">pipeline</span>
          <span className="mbar-track">
            <span className="mbar-fill mbar-pipe" style={{ width: `${(pipeline ?? 0) * 100}%` }} />
          </span>
          <span className="mono">
            <b>{fmt(pipeline)}</b>
          </span>
        </div>
      </div>
      <div className="metric-hint muted">{hint}</div>
    </div>
  );
}

export default function RunComparison({ summary }) {
  return (
    <div className="groups">
      {summary.refusals && (
        <div className="refusal-strip card">
          <div>
            <b>Refusal accuracy</b>
            <span className="muted"> · said “Not found” for questions the documents cannot answer</span>
          </div>
          <div className="refusal-nums">
            <span>
              naive <b className="mono">{summary.refusals.naive}/{summary.refusals.total}</b>
            </span>
            <span>
              pipeline <b className="mono t-accent">{summary.refusals.pipeline}/{summary.refusals.total}</b>
            </span>
          </div>
        </div>
      )}
      {GROUPS.map((group) => {
        const data = summary[group.key];
        return (
          <section key={group.key} className="card group">
            <div className="card-head">
              <h3>{group.title}</h3>
              <span className="muted">{group.note}</span>
            </div>
            {data ? (
              <div className="metric-grid">
                {group.metrics.map(([key, label, hint]) => (
                  <MetricCard key={key} label={label} hint={hint} naive={data.naive?.[key]} pipeline={data.pipeline?.[key]} />
                ))}
              </div>
            ) : (
              <div className="empty">
                Not run yet. Run <b>{group.step}</b> in the panel above.
              </div>
            )}
          </section>
        );
      })}
    </div>
  );
}
