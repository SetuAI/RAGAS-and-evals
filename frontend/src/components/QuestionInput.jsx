// =============================================================================
// QuestionInput — the question box, the naive-comparison switch, and examples
// =============================================================================
// Examples come from the golden set itself (clear / ambiguous / unanswerable),
// so every example is a question the evaluation also scores.

import { useState } from "react";

const TYPE_LABELS = {
  clear: "Clear",
  ambiguous: "Ambiguous",
  unanswerable: "Not in the documents",
};

export default function QuestionInput({ value, onChange, onSubmit, onCancel, running, compareNaive, onToggleNaive, examples }) {
  const [openType, setOpenType] = useState("ambiguous");

  const submit = (event) => {
    event.preventDefault();
    if (!running && value.trim().length >= 3) onSubmit(value.trim());
  };

  const groups = Object.keys(TYPE_LABELS).filter((t) => examples.some((e) => e.type === t));

  return (
    <form className="ask-box card" onSubmit={submit}>
      <label className="ask-label" htmlFor="question">
        Ask about any Sahyadri fund
      </label>
      <div className="ask-row">
        <textarea
          id="question"
          rows={2}
          value={value}
          placeholder="e.g. What is the expense ratio of the bluechip fund?"
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) submit(e); // Enter sends; Shift+Enter adds a new line
          }}
        />
        {running ? (
          <button type="button" className="btn btn-ghost" onClick={onCancel}>
            Stop
          </button>
        ) : (
          <button type="submit" className="btn btn-primary" disabled={value.trim().length < 3}>
            Ask
          </button>
        )}
      </div>

      <div className="ask-options">
        <label className="switch">
          <input type="checkbox" checked={compareNaive} onChange={(e) => onToggleNaive(e.target.checked)} />
          <span className="switch-track" />
          Compare with naive RAG
        </label>
        <span className="hint">Enter to ask · Shift+Enter for a new line</span>
      </div>

      {groups.length > 0 && (
        <div className="examples">
          <div className="example-tabs">
            <span className="muted">Try one from the golden set:</span>
            {groups.map((t) => (
              <button
                type="button"
                key={t}
                className={`chip chip-${t} ${openType === t ? "chip-on" : ""}`}
                onClick={() => setOpenType(t)}
              >
                {TYPE_LABELS[t]}
              </button>
            ))}
          </div>
          <div className="example-list">
            {examples
              .filter((e) => e.type === openType)
              .slice(0, 5)
              .map((e) => (
                <button
                  type="button"
                  key={e.id}
                  className="example"
                  disabled={running}
                  onClick={() => (onChange(e.question), onSubmit(e.question))}
                >
                  <span className="mono muted">{e.id}</span> {e.question}
                </button>
              ))}
          </div>
        </div>
      )}
    </form>
  );
}
