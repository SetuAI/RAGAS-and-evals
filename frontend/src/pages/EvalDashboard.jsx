// =============================================================================
// EvalDashboard — run the four eval scripts and read their results
// =============================================================================
// Top:    the four steps (F1 → F4), each with a Run button and its last run time.
//         A running step streams its printed lines into the console.
// Middle: naive vs pipeline, one card per metric (RunComparison).
// Bottom: one row per golden question (MetricsTable).
//
// The numbers always come from the files the scripts save in eval/results/;
// this page never computes a metric itself.

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client.js";
import RunComparison from "../components/RunComparison.jsx";
import MetricsTable from "../components/MetricsTable.jsx";

const STEPS = [
  { id: "collect_answers", code: "F1", title: "Collect answers", file: "answers", key: true,
    what: "Runs naive RAG and the pipeline on every golden question." },
  { id: "retrieval_metrics", code: "F2", title: "Retrieval metrics", file: "retrieval", key: false,
    what: "Precision, Recall and F1 @5 from chunk labels. No LLM." },
  { id: "custom_judges", code: "F3", title: "Our judges", file: "custom_judges", key: true,
    what: "Groundedness, completeness, relevance with our own prompts." },
  { id: "run_ragas", code: "F4", title: "RAGAS", file: "ragas", key: true,
    what: "Faithfulness, answer relevancy, context precision & recall." },
];

function when(iso) {
  if (!iso) return "never run";
  const d = new Date(iso);
  return d.toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export default function EvalDashboard({ active }) {
  const [sets, setSets] = useState([]);
  const [set, setSet] = useState("v1");
  const [summary, setSummary] = useState(null);
  const [rows, setRows] = useState([]);
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");
  const consoleRef = useRef(null);

  const refresh = useCallback(() => {
    setError("");
    Promise.all([api.evalSummary(set), api.evalQuestions(set)]).then(
      ([s, q]) => (setSummary(s), setRows(q)),
      (e) => setError(e.message),
    );
  }, [set]);

  useEffect(() => {
    api.evalSets().then((list) => (setSets(list), list.length && !list.includes(set) && setSet(list[0])), (e) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (active) refresh(); // reload whenever the tab is opened, so new results appear
  }, [active, refresh]);

  useEffect(() => {
    // While a job runs, ask for its status and log once a second.
    if (!job || job.status !== "running") return;
    const timer = setInterval(() => {
      api.job(job.id).then((j) => {
        setJob(j);
        if (j.status !== "running") refresh(); // finished → load the new numbers
      }, (e) => (setError(e.message), setJob(null)));
    }, 1000);
    return () => clearInterval(timer);
  }, [job, refresh]);

  useEffect(() => {
    consoleRef.current?.scrollTo({ top: consoleRef.current.scrollHeight }); // keep the newest line visible
  }, [job?.log?.length]);

  const run = (step) => {
    setError("");
    api.runEval(step, set).then(setJob, (e) => setError(e.message));
  };

  const busy = job?.status === "running";

  return (
    <div className="eval-page">
      <div className="eval-head">
        <div>
          <h2>Evaluation</h2>
          <p className="muted">
            Golden set <b>{set}</b>: {rows.length} questions
            {summary?.answers_created && <> · answers collected {when(summary.answers_created)}</>}
          </p>
        </div>
        <div className="eval-controls">
          {sets.length > 1 && (
            <div className="seg">
              {sets.map((s) => (
                <button key={s} type="button" className={set === s ? "seg-on" : ""} onClick={() => setSet(s)}>
                  {s}
                </button>
              ))}
            </div>
          )}
          <button type="button" className="btn btn-ghost" onClick={refresh}>
            Refresh
          </button>
        </div>
      </div>

      {error && <div className="alert">{error}</div>}

      <section className="card runner">
        <div className="steps-run">
          {STEPS.map((s, i) => {
            const file = summary?.files?.[s.file];
            const isThis = job?.step === s.id;
            const blocked = i > 0 && !summary?.files?.answers?.exists; // F2–F4 need F1's answers file
            return (
              <div key={s.id} className={`run-step ${file?.exists ? "run-step-done" : ""} ${isThis && busy ? "run-step-busy" : ""}`}>
                <div className="run-step-top">
                  <span className="mono run-code">{s.code}</span>
                  <span className={`tag ${s.key ? "tag-warn" : "tag-kept"}`}>{s.key ? "needs key" : "free"}</span>
                </div>
                <div className="run-title">{s.title}</div>
                <div className="run-what muted">{s.what}</div>
                <div className="run-foot">
                  <span className="muted">{file?.exists ? `✓ ${when(file.modified)}` : "never run"}</span>
                  <button
                    type="button"
                    className="btn btn-small"
                    disabled={busy || blocked}
                    title={blocked ? "Run F1 first: it creates the answers file the other steps read" : ""}
                    onClick={() => run(s.id)}
                  >
                    {isThis && busy ? "Running…" : "Run"}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
        {job && (
          <div className="console-wrap">
            <div className="console-head">
              <span className="mono">
                $ python3 -m eval.{job.step} --set {job.set}
              </span>
              <span className={`job-status job-${job.status}`}>{job.status}</span>
            </div>
            <pre className="console" ref={consoleRef}>
              {job.log.join("\n") || "starting…"}
            </pre>
          </div>
        )}
      </section>

      {summary && <RunComparison summary={summary} />}
      {rows.length > 0 && <MetricsTable rows={rows} />}
    </div>
  );
}
