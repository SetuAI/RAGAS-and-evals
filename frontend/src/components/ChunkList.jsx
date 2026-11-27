// =============================================================================
// ChunkList — the chunks the LLM read, and how reranking reordered them
// =============================================================================
// Two views:
//   "Top 5 (reranked)" — what the generator saw, with the cross-encoder score and
//                        how far each chunk MOVED compared with vector order
//   "All candidates"   — every unique chunk in vector order (smallest distance
//                        first), with the 5 that survived marked
// Movement is the point: when F05:load_structure jumps from #2 to #1, you are
// watching the reranker fix what vector search got wrong.

import { useEffect, useRef, useState } from "react";

function ScoreBar({ value, max = 1, tone = "accent" }) {
  const width = value == null ? 0 : Math.max(2, Math.min(100, (value / max) * 100));
  return (
    <span className="bar">
      <span className={`bar-fill bar-${tone}`} style={{ width: `${width}%` }} />
    </span>
  );
}

function Movement({ vectorRank, finalRank }) {
  if (!vectorRank) return null;
  const moved = vectorRank - finalRank; // positive = moved up
  if (moved === 0) return <span className="move move-same" title="Same place as in vector search">=</span>;
  return (
    <span className={`move ${moved > 0 ? "move-up" : "move-down"}`} title={`Vector search ranked it #${vectorRank}`}>
      {moved > 0 ? "▲" : "▼"} {Math.abs(moved)} <span className="muted">from #{vectorRank}</span>
    </span>
  );
}

function ChunkRow({ chunk, rank, vectorRank, cited, active, onSelect, showRerank }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    // When a citation chip is clicked: open this chunk and scroll it into view.
    if (active) {
      setOpen(true);
      ref.current?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [active]);

  const body = chunk.text.split("\n").slice(1).join("\n"); // drop the "Fund: … | Section: …" header line

  return (
    <li ref={ref} className={`chunk ${active ? "chunk-active" : ""} ${cited ? "chunk-cited" : ""}`}>
      <button type="button" className="chunk-head" onClick={() => (setOpen(!open), onSelect?.(chunk.chunk_id))}>
        <span className="chunk-rank mono">#{rank}</span>
        <span className="chunk-id">
          <span className="mono">{chunk.label}</span>
          <span className="chunk-fund">
            {chunk.fund_name} · {chunk.section_title}
          </span>
        </span>
        <span className="chunk-scores">
          {showRerank ? (
            <>
              <span className="score-label">rerank</span>
              <ScoreBar value={chunk.rerank_score} />
              <span className="mono">{chunk.rerank_score?.toFixed(3)}</span>
            </>
          ) : (
            <>
              <span className="score-label">distance</span>
              <span className="mono">{chunk.distance?.toFixed(3)}</span>
            </>
          )}
        </span>
        <span className="chunk-tags">
          {showRerank && <Movement vectorRank={vectorRank} finalRank={rank} />}
          {cited && <span className="tag tag-cited">cited</span>}
          {!showRerank && chunk.kept && <span className="tag tag-kept">top 5</span>}
        </span>
      </button>
      {open && (
        <div className="chunk-body">
          {chunk.query && (
            <div className="chunk-query muted">
              found by: <i>“{chunk.query}”</i> · distance <span className="mono">{chunk.distance?.toFixed(3)}</span>
            </div>
          )}
          <pre>{body}</pre>
        </div>
      )}
    </li>
  );
}

export default function ChunkList({ reranked, unique, citations, activeId, onSelect }) {
  const [view, setView] = useState("top");
  const vectorRank = Object.fromEntries(unique.map((c, i) => [c.chunk_id, i + 1]));
  const keptIds = new Set(reranked.map((c) => c.chunk_id));
  const cited = new Set(citations);

  useEffect(() => {
    if (activeId) setView("top"); // citations always point into the top 5
  }, [activeId]);

  return (
    <section className="card chunks">
      <div className="card-head">
        <h3>Context</h3>
        <div className="seg">
          <button type="button" className={view === "top" ? "seg-on" : ""} onClick={() => setView("top")}>
            Top {reranked.length} (reranked)
          </button>
          <button type="button" className={view === "all" ? "seg-on" : ""} onClick={() => setView("all")}>
            All {unique.length} candidates
          </button>
        </div>
      </div>
      <ul className="chunk-list">
        {view === "top"
          ? reranked.map((c, i) => (
              <ChunkRow
                key={c.chunk_id}
                chunk={c}
                rank={i + 1}
                vectorRank={vectorRank[c.chunk_id]}
                cited={cited.has(c.chunk_id)}
                active={activeId === c.chunk_id}
                onSelect={onSelect}
                showRerank
              />
            ))
          : unique.map((c, i) => (
              <ChunkRow key={c.chunk_id} chunk={{ ...c, kept: keptIds.has(c.chunk_id) }} rank={i + 1} cited={cited.has(c.chunk_id)} />
            ))}
      </ul>
    </section>
  );
}
