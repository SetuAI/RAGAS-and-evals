// =============================================================================
// AskPage — ask a question, watch the graph run, read the cited answer
// =============================================================================
// Data flow:
//   askStream() ──events──► applyEvent() ──► trace (drives TraceViewer)
//                                         └─► result (drives AnswerCard + ChunkList)
//
// applyEvent() knows the graph's shape, so it can mark the NEXT step "active"
// before that step's event arrives. That is what makes the trace feel live.

import { useEffect, useRef, useState } from "react";
import { api, askStream } from "../api/client.js";
import QuestionInput from "../components/QuestionInput.jsx";
import TraceViewer from "../components/TraceViewer.jsx";
import AnswerCard, { AnswerText, isRefusal } from "../components/AnswerCard.jsx";
import ChunkList from "../components/ChunkList.jsx";
import AmbiguityBadge from "../components/AmbiguityBadge.jsx";

const EMPTY_TRACE = { nodes: {}, runs: [], expected: null };

// -----------------------------------------------------------------------------
// applyEvent — fold one streamed "node" event into the trace
// -----------------------------------------------------------------------------
function applyEvent(trace, event) {
  const nodes = { ...trace.nodes };
  const done = (name, data) => (nodes[name] = { status: "done", ms: event.elapsed_ms, data });
  const activate = (name) => (nodes[name] = { status: "active" });
  let { runs, expected } = trace;

  switch (event.node) {
    case "ambiguity_checker":
      done("ambiguity_checker", event);
      if (event.is_ambiguous) {
        activate("query_expander");
      } else {
        nodes.query_expander = { status: "skipped" }; // clear question → straight to one retriever run
        activate("retriever");
        expected = 1;
      }
      break;
    case "query_expander":
      done("query_expander", event);
      activate("retriever");
      expected = event.queries.length; // 4 parallel runs on their way
      break;
    case "retriever":
      runs = [...runs, { query: event.query, count: event.count, ms: event.elapsed_ms }];
      if (runs.length >= (expected ?? 1)) {
        done("retriever", { runs });
        activate("deduplicator");
      } else {
        nodes.retriever = { status: "active" };
      }
      break;
    case "deduplicator":
      done("deduplicator", event);
      activate("reranker");
      break;
    case "reranker":
      done("reranker", event);
      activate("generator");
      break;
    case "generator":
      done("generator", event);
      break;
    default:
      break;
  }
  return { nodes, runs, expected };
}

function markError(trace) {
  // Whatever step was running when the error came is the one that failed.
  const nodes = Object.fromEntries(
    Object.entries(trace.nodes).map(([k, v]) => [k, v.status === "active" ? { ...v, status: "error" } : v]),
  );
  return { ...trace, nodes };
}

// -----------------------------------------------------------------------------
// NaiveComparison — the "before" system next to ours
// -----------------------------------------------------------------------------
function NaiveComparison({ naive, result }) {
  const refused = isRefusal(naive.answer);
  return (
    <section className="card compare">
      <div className="card-head">
        <h3>Naive RAG vs our pipeline</h3>
        <span className="muted">same LLM, same 5-chunk budget</span>
      </div>
      <div className="compare-grid">
        <div className="compare-col compare-naive">
          <div className="compare-title">
            Naive RAG <span className="muted">· top 5 by vector distance · loose prompt</span>
          </div>
          <div className="answer-text">{naive.answer}</div>
          <div className="compare-meta">
            <span className={`tag ${refused ? "tag-kept" : "tag-warn"}`}>{refused ? "refused" : "no citations"}</span>
            {naive.chunks.map((c) => (
              <span key={c.chunk_id} className={`mono pill ${result.citations.includes(c.chunk_id) ? "pill-hit" : ""}`}>
                {c.label}
              </span>
            ))}
          </div>
        </div>
        <div className="compare-col compare-pipeline">
          <div className="compare-title">
            Pipeline <span className="muted">· {result.is_ambiguous ? "expanded ×4 · " : ""}reranked · grounded prompt</span>
          </div>
          <AnswerText answer={result.answer} />
          <div className="compare-meta">
            <span className="tag tag-cited">{result.citations.length} cited</span>
            {result.reranked_chunks.map((c) => (
              <span key={c.chunk_id} className={`mono pill ${result.citations.includes(c.chunk_id) ? "pill-hit" : ""}`}>
                {c.label}
              </span>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

// -----------------------------------------------------------------------------
// The page
// -----------------------------------------------------------------------------
export default function AskPage({ pendingQuestion }) {
  const [question, setQuestion] = useState("");
  const [compareNaive, setCompareNaive] = useState(false);
  const [examples, setExamples] = useState([]);
  const [running, setRunning] = useState(false);
  const [trace, setTrace] = useState(EMPTY_TRACE);
  const [result, setResult] = useState(null);
  const [naive, setNaive] = useState(null);
  const [naivePending, setNaivePending] = useState(false);
  const [error, setError] = useState("");
  const [activeId, setActiveId] = useState(null); // the chunk a citation chip points at
  const abortRef = useRef(null);

  useEffect(() => {
    // Golden-set questions as examples (silently skipped if the backend is down).
    api.evalSets()
      .then((sets) => (sets.length ? api.golden(sets[0]) : []))
      .then(setExamples)
      .catch(() => {});
  }, []);

  const ask = async (q, withNaive = compareNaive) => {
    abortRef.current?.abort(); // a new question cancels the old one
    const controller = new AbortController();
    abortRef.current = controller;

    setRunning(true);
    setError("");
    setResult(null);
    setNaive(null);
    setNaivePending(withNaive);
    setActiveId(null);
    setTrace({ ...EMPTY_TRACE, nodes: { ambiguity_checker: { status: "active" } } });

    try {
      await askStream(
        q,
        withNaive,
        (name, data) => {
          if (name === "node") setTrace((t) => applyEvent(t, data));
          else if (name === "done") setResult(data);
          else if (name === "naive") (setNaive(data), setNaivePending(false));
          else if (name === "error") throw new Error(data.message);
        },
        controller.signal,
      );
    } catch (e) {
      if (e.name !== "AbortError") {
        setError(e.message);
        setTrace(markError);
      }
    } finally {
      setRunning(false);
      setNaivePending(false);
    }
  };

  useEffect(() => {
    // Deep link: /?q=What+is+the+YTM%3F&naive=1 asks that question as soon as the page opens.
    const params = new URLSearchParams(window.location.search);
    const q = params.get("q");
    if (q) {
      const withNaive = params.get("naive") === "1";
      setQuestion(q);
      setCompareNaive(withNaive);
      ask(q, withNaive);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    // A question sent from the Funds page.
    if (pendingQuestion) {
      setQuestion(pendingQuestion.question);
      ask(pendingQuestion.question);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingQuestion]);

  const started = Object.keys(trace.nodes).length > 0;
  const ambiguity = trace.nodes.ambiguity_checker?.data;

  return (
    <div className="ask-page">
      <QuestionInput
        value={question}
        onChange={setQuestion}
        onSubmit={ask}
        onCancel={() => abortRef.current?.abort()}
        running={running}
        compareNaive={compareNaive}
        onToggleNaive={setCompareNaive}
        examples={examples}
      />

      {error && (
        <div className="alert">
          <b>Something failed:</b> {error}
        </div>
      )}

      {!started && <Intro />}

      {started && (
        <>
          {ambiguity && (
            <div className="amb-row">
              <AmbiguityBadge isAmbiguous={ambiguity.is_ambiguous} reason={ambiguity.ambiguity_reason} />
            </div>
          )}
          <TraceViewer trace={trace} />
        </>
      )}

      {result && (
        <div className="result-grid">
          <AnswerCard result={result} onCite={setActiveId} activeId={activeId} />
          <ChunkList
            reranked={result.reranked_chunks}
            unique={result.unique_chunks}
            citations={result.citations}
            activeId={activeId}
            onSelect={setActiveId}
          />
        </div>
      )}

      {result && naive && <NaiveComparison naive={naive} result={result} />}
      {result && naivePending && <div className="card loading-line">Running naive RAG for comparison…</div>}
    </div>
  );
}

function Intro() {
  return (
    <section className="intro">
      <div className="intro-item">
        <span className="intro-num">1</span>
        <div>
          <b>Ambiguous questions fan out.</b> “The bluechip fund” matches two schemes, so the graph writes four queries and
          searches them in parallel.
        </div>
      </div>
      <div className="intro-item">
        <span className="intro-num">2</span>
        <div>
          <b>The reranker reorders.</b> Vector search is rough; a cross-encoder reads question and chunk together and moves
          the right fund’s chunk to the top.
        </div>
      </div>
      <div className="intro-item">
        <span className="intro-num">3</span>
        <div>
          <b>Every fact is cited.</b> Click a citation to see its chunk. If the documents don’t say it, the answer is “Not
          found”.
        </div>
      </div>
    </section>
  );
}
