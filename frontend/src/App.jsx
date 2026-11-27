// =============================================================================
// App.jsx — the page frame: header, tabs, backend status, and the three pages
// =============================================================================
// No router library: the current tab is plain state. The Funds page can send a
// question to the Ask page ("Ask about this fund") through `askQuestion`.

import { useEffect, useState } from "react";
import { api } from "./api/client.js";
import AskPage from "./pages/AskPage.jsx";
import FundsPage from "./pages/FundsPage.jsx";
import EvalDashboard from "./pages/EvalDashboard.jsx";

const TABS = [
  { id: "ask", label: "Ask" },
  { id: "funds", label: "Funds" },
  { id: "eval", label: "Evaluation" },
];

function Logo() {
  // Three peaks: the Sahyadri range the made-up fund house is named after.
  return (
    <svg className="logo" viewBox="0 0 48 32" aria-hidden="true">
      <path d="M1 30 14 9l6 9 6-11 21 23Z" fill="var(--accent)" />
      <path d="M14 9l3.2 5-3.2-1.6-3 1.8Z M26 7l3.6 4.6-3.6-1.4-3.4 1.6Z" fill="var(--card)" opacity=".9" />
    </svg>
  );
}

function HealthDot({ health, error }) {
  // Green = ready; amber = backend up but not ready (no key / not ingested); red = backend down.
  let tone = "bad";
  let text = "Backend offline — start uvicorn";
  if (health) {
    const ready = health.openai_key && health.chunks_in_store > 0;
    tone = ready ? "good" : "warn";
    text = !health.openai_key
      ? "No OPENAI_API_KEY in .env"
      : health.chunks_in_store === 0
        ? "Chroma is empty — run ingest"
        : `${health.chunks_in_store} chunks · ${health.funds} funds`;
  }
  return (
    <span className={`health health-${tone}`} title={error || text}>
      <span className="dot" />
      {text}
    </span>
  );
}

// Deep links: ?tab=funds or ?tab=eval opens that page directly (?q=... is read by AskPage).
const URL_TAB = new URLSearchParams(window.location.search).get("tab");

export default function App() {
  const [tab, setTab] = useState(TABS.some((t) => t.id === URL_TAB) ? URL_TAB : "ask");
  const [health, setHealth] = useState(null);
  const [healthError, setHealthError] = useState("");
  const [pendingQuestion, setPendingQuestion] = useState(null); // set by FundsPage, read by AskPage

  useEffect(() => {
    const check = () =>
      api.health().then(
        (h) => (setHealth(h), setHealthError("")),
        (e) => (setHealth(null), setHealthError(e.message)),
      );
    check();
    const timer = setInterval(check, 15000); // re-check every 15 s, so starting the backend later is noticed
    return () => clearInterval(timer);
  }, []);

  const askQuestion = (question) => {
    setPendingQuestion({ question, at: Date.now() }); // `at` makes the same question re-trigger
    setTab("ask");
  };

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <Logo />
          <div>
            <div className="brand-name">Sahyadri Fact-Checker</div>
            <div className="brand-sub">LangGraph RAG over 10 factsheets · evaluated with RAGAS</div>
          </div>
        </div>
        <nav className="tabs" role="tablist">
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              className={`tab ${tab === t.id ? "tab-active" : ""}`}
              onClick={() => setTab(t.id)}
            >
              {t.label}
            </button>
          ))}
        </nav>
        <HealthDot health={health} error={healthError} />
      </header>

      <main className="page">
        {/* Pages stay mounted (just hidden) so switching tabs keeps their state. */}
        <div hidden={tab !== "ask"}>
          <AskPage pendingQuestion={pendingQuestion} />
        </div>
        <div hidden={tab !== "funds"}>
          <FundsPage onAsk={askQuestion} />
        </div>
        <div hidden={tab !== "eval"}>
          <EvalDashboard active={tab === "eval"} />
        </div>
      </main>

      <footer className="footer">
        Fictional funds, for training only. Every answer must cite a chunk — or say “Not found”.
      </footer>
    </div>
  );
}
