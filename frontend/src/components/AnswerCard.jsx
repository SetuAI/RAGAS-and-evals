// =============================================================================
// AnswerCard — the answer, with every [chunk_id] turned into a clickable chip
// =============================================================================
// Clicking a chip highlights that chunk in the chunk list, so you can check the
// fact against its source in one click. "Not found in the documents." gets its
// own style: for an unanswerable question, refusing is the CORRECT behaviour.

const CITATION = /\[(F\d{2}_[a-z_]+)\]/g; // same pattern as src/graph/nodes/generator.py

export function isRefusal(answer) {
  return (answer || "").toLowerCase().includes("not found in the documents");
}

function renderInline(text, keyPrefix) {
  // Minimal markdown: **bold** only. Everything else stays as plain text.
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? <strong key={`${keyPrefix}-${i}`}>{part.slice(2, -2)}</strong> : part,
  );
}

export function AnswerText({ answer, validIds, onCite, activeId }) {
  // Split the answer into text pieces and citation chips, in order.
  const pieces = [];
  let last = 0;
  for (const match of answer.matchAll(CITATION)) {
    pieces.push(...renderInline(answer.slice(last, match.index), `t${last}`));
    const id = match[1];
    const known = validIds ? validIds.has(id) : true; // an ID the LLM invented is shown struck through
    pieces.push(
      <button
        key={`c${match.index}`}
        type="button"
        className={`cite ${known ? "" : "cite-bad"} ${activeId === id ? "cite-on" : ""}`}
        onClick={() => known && onCite?.(id)}
        title={known ? "Show this chunk" : "This ID was not in the chunks given to the LLM"}
      >
        {id.replace("_", ":")}
      </button>,
    );
    last = match.index + match[0].length;
  }
  pieces.push(...renderInline(answer.slice(last), `t${last}`));
  return <div className="answer-text">{pieces}</div>;
}

export default function AnswerCard({ result, onCite, activeId }) {
  const refusal = isRefusal(result.answer);
  const validIds = new Set(result.reranked_chunks.map((c) => c.chunk_id));

  return (
    <section className={`card answer ${refusal ? "answer-refusal" : ""}`}>
      <div className="card-head">
        <h3>{refusal ? "Not in the documents" : "Answer"}</h3>
        <span className="muted mono">{result.seconds}s</span>
      </div>
      {refusal && (
        <p className="refusal-note">
          The pipeline refused instead of guessing. For a fund that does not exist, or a fact no factsheet holds, that is the
          right answer.
        </p>
      )}
      <AnswerText answer={result.answer} validIds={validIds} onCite={onCite} activeId={activeId} />
      <div className="answer-foot">
        <span className="muted">Cited:</span>
        {result.citations.length ? (
          result.citations.map((id) => (
            <button key={id} type="button" className={`cite ${activeId === id ? "cite-on" : ""}`} onClick={() => onCite(id)}>
              {id.replace("_", ":")}
            </button>
          ))
        ) : (
          <span className="muted">none</span>
        )}
      </div>
    </section>
  );
}
