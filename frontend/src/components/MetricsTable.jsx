// =============================================================================
// MetricsTable — every golden question, every score, colour-coded
// =============================================================================
// Averages hide failures. This table shows them: a red cell is one question
// where one metric went wrong. Click a row to read both answers, the golden
// labels vs the retrieved labels, and what the judge said was unsupported.

import { Fragment, useState } from "react";
import { AnswerText } from "./AnswerCard.jsx";

const COLUMNS = [
  ["precision", "P@5"],
  ["recall", "R@5"],
  ["groundedness", "Ground."],
  ["completeness", "Compl."],
  ["answer_relevance", "Relev."],
  ["faithfulness", "Faith."],
  ["answer_relevancy", "Ans.rel."],
  ["context_precision", "Ctx P"],
  ["context_recall", "Ctx R"],
];

function heat(v) {
  // 0 → red, 0.5 → amber, 1 → green. Uses the CSS variables so dark mode works.
  if (v == null || typeof v !== "number") return {};
  const tone = v >= 0.8 ? "good" : v >= 0.5 ? "warn" : "bad";
  return { "--cell": `var(--${tone}-soft)`, "--cell-ink": `var(--${tone})` };
}

function Cell({ value }) {
  if (value == null || typeof value !== "number") return <td className="cell cell-empty">·</td>;
  return (
    <td className="cell mono" style={heat(value)}>
      {value.toFixed(2)}
    </td>
  );
}

function Labels({ title, labels, relevant }) {
  return (
    <div className="labels">
      <span className="muted">{title}</span>
      {labels.map((l) => (
        <span key={l} className={`mono pill ${relevant.includes(l) ? "pill-hit" : ""}`}>
          {l}
        </span>
      ))}
    </div>
  );
}

function Detail({ row }) {
  return (
    <div className="qdetail">
      <div className="qdetail-ref">
        <span className="muted">Reference answer</span>
        <p>{row.reference || <i className="muted">— none: the documents cannot answer this —</i>}</p>
        {row.relevant?.length > 0 && <Labels title="Golden labels" labels={row.relevant} relevant={row.relevant} />}
      </div>
      <div className="qdetail-cols">
        {["naive", "pipeline"].map((system) => {
          const a = row.answers[system];
          const s = row.scores[system] || {};
          return (
            <div key={system} className={`qdetail-col qdetail-${system}`}>
              <div className="compare-title">{system === "naive" ? "Naive RAG" : "Pipeline"}</div>
              {a ? (
                <>
                  <AnswerText answer={a.answer} />
                  <Labels title="Retrieved" labels={a.labels} relevant={row.relevant || []} />
                  {s.unsupported_claims && (
                    <p className="judge-note">
                      <b>Unsupported:</b> {s.unsupported_claims}
                    </p>
                  )}
                  {s.missing_facts && (
                    <p className="judge-note">
                      <b>Missing:</b> {s.missing_facts}
                    </p>
                  )}
                </>
              ) : (
                <p className="muted">No answer yet — run F1 · collect_answers.</p>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function MetricsTable({ rows }) {
  const [system, setSystem] = useState("pipeline");
  const [type, setType] = useState("all");
  const [open, setOpen] = useState(null);

  const types = ["all", ...new Set(rows.map((r) => r.type))];
  const shown = rows.filter((r) => type === "all" || r.type === type);

  return (
    <section className="card qtable">
      <div className="card-head">
        <h3>Per question</h3>
        <div className="qtable-filters">
          <div className="seg">
            {types.map((t) => (
              <button key={t} type="button" className={type === t ? "seg-on" : ""} onClick={() => setType(t)}>
                {t}
              </button>
            ))}
          </div>
          <div className="seg">
            {["naive", "pipeline"].map((s) => (
              <button key={s} type="button" className={system === s ? "seg-on" : ""} onClick={() => setSystem(s)}>
                {s}
              </button>
            ))}
          </div>
        </div>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th className="th-q">Question</th>
              {COLUMNS.map(([key, label]) => (
                <th key={key} className="th-num">
                  {label}
                </th>
              ))}
              <th className="th-num">Refused</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((row) => {
              const s = row.scores[system] || {};
              const isOpen = open === row.id;
              return (
                <Fragment key={row.id}>
                  <tr className={`qrow ${isOpen ? "qrow-open" : ""}`} onClick={() => setOpen(isOpen ? null : row.id)}>
                    <td className="mono">{row.id}</td>
                    <td className="td-q">
                      <span className={`chip chip-${row.type} chip-small`}>{row.type}</span> {row.question}
                    </td>
                    {COLUMNS.map(([key]) => (
                      <Cell key={key} value={s[key]} />
                    ))}
                    <td className="cell">
                      {row.type === "unanswerable" && typeof s.refused === "boolean" ? (s.refused ? "✓" : "✗") : "·"}
                    </td>
                  </tr>
                  {isOpen && (
                    <tr className="qdetail-row">
                      <td colSpan={COLUMNS.length + 3}>
                        <Detail row={row} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
