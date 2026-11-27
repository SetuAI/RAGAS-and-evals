// =============================================================================
// FundsPage — the 10 funds: what the PDFs say, and what the retriever searches
// =============================================================================
// Left: one card per fund. Right: the selected fund, in three tabs:
//   Overview — key facts, a riskometer, returns vs benchmark, top holdings
//   Chunks   — its 11 chunks exactly as stored in Chroma (what RAG really sees)
//   PDF      — the factsheet itself
// "Ask about this fund" sends a ready-made question to the Ask page.

import { useEffect, useState } from "react";
import { api } from "../api/client.js";

const RISK_LEVELS = ["Low", "Low to Moderate", "Moderate", "Moderately High", "High", "Very High"];

const pct = (text) => {
  const n = parseFloat(String(text).replace(/[^0-9.-]/g, "")); // "14.2%" → 14.2
  return Number.isFinite(n) ? n : null;
};

// -----------------------------------------------------------------------------
// Riskometer — a half-dial with six bands and a needle, like the real one
// -----------------------------------------------------------------------------
function Riskometer({ level }) {
  const index = Math.max(0, RISK_LEVELS.indexOf(level));
  const colors = ["#3f9d5a", "#8cbf4a", "#e2c53d", "#e89a35", "#df6b2f", "#c2402a"];
  const cx = 60, cy = 58, r = 48;
  const point = (angle, radius) => [cx + radius * Math.cos(angle), cy - radius * Math.sin(angle)];
  const bands = colors.map((color, i) => {
    const a0 = Math.PI - (i * Math.PI) / 6;       // each band covers 30° of the half circle
    const a1 = Math.PI - ((i + 1) * Math.PI) / 6;
    const [x0, y0] = point(a0, r);
    const [x1, y1] = point(a1, r);
    return <path key={i} d={`M${x0} ${y0} A${r} ${r} 0 0 1 ${x1} ${y1}`} stroke={color} strokeWidth="14" fill="none" />;
  });
  const needle = Math.PI - ((index + 0.5) * Math.PI) / 6; // point at the middle of the band
  const [nx, ny] = point(needle, r - 12);
  return (
    <figure className="riskometer">
      <svg viewBox="0 0 120 68" role="img" aria-label={`Riskometer: ${level}`}>
        {bands}
        <line x1={cx} y1={cy} x2={nx} y2={ny} stroke="var(--ink)" strokeWidth="3" strokeLinecap="round" />
        <circle cx={cx} cy={cy} r="4.5" fill="var(--ink)" />
      </svg>
      <figcaption>{level}</figcaption>
    </figure>
  );
}

// -----------------------------------------------------------------------------
// ReturnsChart — grouped bars: fund vs benchmark for each period
// -----------------------------------------------------------------------------
function ReturnsChart({ returns }) {
  const rows = returns.columns.map((label, i) => ({ label, fund: pct(returns.fund[i]), bench: pct(returns.benchmark[i]) }));
  const max = Math.max(...rows.flatMap((r) => [r.fund ?? 0, r.bench ?? 0]), 1);
  return (
    <div className="returns">
      <div className="legend">
        <span><i className="sw sw-fund" /> Fund</span>
        <span><i className="sw sw-bench" /> Benchmark</span>
      </div>
      {rows.map((r) => {
        const beat = r.fund != null && r.bench != null && r.fund >= r.bench;
        return (
          <div key={r.label} className="ret-row">
            <span className="ret-label">{r.label}</span>
            <div className="ret-bars">
              <span className="ret-bar ret-fund" style={{ width: `${((r.fund ?? 0) / max) * 100}%` }} />
              <span className="ret-bar ret-bench" style={{ width: `${((r.bench ?? 0) / max) * 100}%` }} />
            </div>
            <span className={`ret-val mono ${beat ? "t-good" : "t-bad"}`}>
              {r.fund?.toFixed(2)}% <span className="muted">/ {r.bench?.toFixed(2)}%</span>
            </span>
          </div>
        );
      })}
    </div>
  );
}

function BarList({ title, rows }) {
  // [["HDFC Bank Ltd.", "9.4%"], ...] → labelled horizontal bars
  const max = Math.max(...rows.map((r) => pct(r[1]) ?? 0), 1);
  return (
    <div className="barlist">
      <h4>{title}</h4>
      {rows.map(([name, value]) => (
        <div key={name} className="barlist-row">
          <span className="barlist-name">{name}</span>
          <span className="bar">
            <span className="bar-fill bar-accent" style={{ width: `${((pct(value) ?? 0) / max) * 100}%` }} />
          </span>
          <span className="mono">{value}</span>
        </div>
      ))}
    </div>
  );
}

// -----------------------------------------------------------------------------
// FundDetail — the right-hand panel
// -----------------------------------------------------------------------------
function FundDetail({ fundId, onAsk }) {
  const [fund, setFund] = useState(null);
  const [chunks, setChunks] = useState(null);
  const [tab, setTab] = useState("overview");
  const [error, setError] = useState("");

  useEffect(() => {
    setFund(null);
    setChunks(null);
    setError("");
    api.fund(fundId).then(setFund, (e) => setError(e.message));
  }, [fundId]);

  useEffect(() => {
    if (tab === "chunks" && !chunks) api.fundChunks(fundId).then(setChunks, (e) => setError(e.message));
  }, [tab, chunks, fundId]);

  if (error) return <div className="alert">{error}</div>;
  if (!fund) return <div className="card loading-line">Loading {fundId}…</div>;

  const facts = [
    ["Category", fund.category],
    ["Benchmark", fund.benchmark],
    ["Launched", fund.launch_date],
    ["AUM", `Rs ${fund.aum_cr} cr`],
    ["Expense ratio", `Direct ${fund.expense_ratio.Direct} · Regular ${fund.expense_ratio.Regular}`],
    ["NAV (Growth)", `Direct ${fund.nav["Direct - Growth"]} · Regular ${fund.nav["Regular - Growth"]}`],
    ["Exit load", fund.exit_load],
    ["Min SIP", fund.min_sip],
    ["Fund manager", fund.fund_managers.map((m) => `${m.name} (since ${m.since})`).join(", ")],
  ];
  const short = fund.name.replace("Sahyadri ", "");

  return (
    <section className="card fund-detail">
      <div className="fund-detail-head">
        <div>
          <span className="fund-id mono">{fund.id}</span>
          <h2>{fund.name}</h2>
          <p className="muted">{fund.type}</p>
        </div>
        <Riskometer level={fund.riskometer} />
      </div>

      <div className="ask-about">
        {[`What is the exit load of ${fund.name}?`, `Who manages ${fund.name}?`, `What is the expense ratio of the ${short}?`].map((q) => (
          <button key={q} type="button" className="example" onClick={() => onAsk(q)}>
            Ask → {q}
          </button>
        ))}
      </div>

      <div className="seg seg-wide">
        {["overview", "chunks", "pdf"].map((t) => (
          <button key={t} type="button" className={tab === t ? "seg-on" : ""} onClick={() => setTab(t)}>
            {t === "overview" ? "Overview" : t === "chunks" ? "Chunks (what RAG searches)" : "Factsheet PDF"}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div className="fund-overview">
          <dl className="facts">
            {facts.map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
          <div className="fund-charts">
            <h4>Returns vs benchmark <span className="muted">as on {fund.as_on}</span></h4>
            <ReturnsChart returns={fund.returns} />
            <BarList title={fund.holdings_title} rows={fund.holdings} />
            <BarList title={fund.breakup_title} rows={fund.breakup} />
          </div>
        </div>
      )}

      {tab === "chunks" && (
        <div className="fund-chunks">
          <p className="muted">
            One chunk per factsheet section. The first line of each chunk is the header the chunker adds, so the embedding
            “knows” which fund it belongs to.
          </p>
          {!chunks ? (
            <div className="loading-line">Loading chunks…</div>
          ) : (
            chunks.map((c) => (
              <details key={c.chunk_id} className="chunk-static">
                <summary>
                  <span className="mono">{c.label}</span>
                  <span className="muted">{c.section_title}</span>
                  <span className="muted mono">{c.text.length} chars</span>
                </summary>
                <pre>{c.text}</pre>
              </details>
            ))
          )}
        </div>
      )}

      {tab === "pdf" && <iframe className="pdf" title={`${fund.name} factsheet`} src={api.fundPdfUrl(fund.id)} />}
    </section>
  );
}

// -----------------------------------------------------------------------------
// The page
// -----------------------------------------------------------------------------
export default function FundsPage({ onAsk }) {
  const [funds, setFunds] = useState([]);
  const [selected, setSelected] = useState("F05");
  const [error, setError] = useState("");

  useEffect(() => {
    api.funds().then(setFunds, (e) => setError(e.message));
  }, []);

  if (error) return <div className="alert">Could not load funds: {error}</div>;

  return (
    <div className="funds-page">
      <aside className="fund-grid">
        {funds.map((f) => {
          const oneYear = pct(f.returns.fund[f.returns.columns.indexOf("1 Year")]);
          return (
            <button
              key={f.id}
              type="button"
              className={`fund-card ${selected === f.id ? "fund-card-on" : ""}`}
              onClick={() => setSelected(f.id)}
            >
              <span className="fund-id mono">{f.id}</span>
              <span className="fund-name">{f.name.replace("Sahyadri ", "")}</span>
              <span className="fund-cat muted">{f.category}</span>
              <span className="fund-stats">
                <span>
                  <small>1Y</small> <b className="mono">{oneYear?.toFixed(1)}%</b>
                </span>
                <span>
                  <small>TER</small> <b className="mono">{f.expense_ratio.Direct}</b>
                </span>
                <span className={`risk-dot risk-${RISK_LEVELS.indexOf(f.riskometer)}`} title={`Risk: ${f.riskometer}`} />
              </span>
            </button>
          );
        })}
      </aside>
      {funds.length > 0 && <FundDetail fundId={selected} onAsk={onAsk} />}
    </div>
  );
}
