import { useEffect, useRef, useState } from "react";
import Chat from "./Chat.jsx";
import Evidence from "./Evidence.jsx";
import VerdictPanel from "./VerdictPanel.jsx";
import { CHECK_GROUPS, CHECKS, EXAMPLES, LABELS, SCAM_TYPES } from "./content.js";
import Icon from "./icons.jsx";

const MAX_CHARS = 2000;
const reduceMotion = typeof window !== "undefined" &&
  window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
const STEP_MS = reduceMotion ? 0 : 300;
const REVEAL_MS = reduceMotion ? 0 : 140;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export default function App() {
  const [text, setText] = useState("");
  const [phase, setPhase] = useState("idle"); // idle | checking | revealing | done
  const [progress, setProgress] = useState(0);
  const [revealed, setRevealed] = useState(0);
  const [result, setResult] = useState(null);
  const [snippet, setSnippet] = useState("");
  const [error, setError] = useState("");
  const [stats, setStats] = useState(null);
  const inputRef = useRef(null);
  const resultRef = useRef(null);

  const loadStats = () =>
    fetch("/api/stats").then((r) => (r.ok ? r.json() : null)).then(setStats).catch(() => {});
  useEffect(() => { loadStats(); }, []);

  async function check(e) {
    e?.preventDefault();
    const message = text.trim();
    if (!message || phase === "checking" || phase === "revealing") return;
    setError("");
    setResult(null);
    setRevealed(0);
    setProgress(0);
    setSnippet(message.length > 60 ? message.slice(0, 60) + "…" : message);
    setPhase("checking");

    // Walk through the check names while the request runs (the last one waits for the AI).
    let stop = false;
    const ticker = (async () => {
      for (let i = 0; i < CHECKS.length - 1 && !stop; i++) {
        setProgress(i);
        await sleep(STEP_MS);
      }
      if (!stop) setProgress(CHECKS.length - 1);
    })();

    try {
      const res = await fetch("/api/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: message }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (${res.status})`);
      }
      const data = await res.json();
      await ticker;
      stop = true;
      setResult(data);
      setPhase("revealing");
      resultRef.current?.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
      for (let i = 1; i <= data.signals.length; i++) {
        setRevealed(i);
        await sleep(REVEAL_MS);
      }
      setPhase("done");
      loadStats();
    } catch (err) {
      stop = true;
      setPhase("idle");
      setError(err.message || "Something went wrong. Please try again.");
    }
  }

  function tryExample(example) {
    setText(example);
    setPhase("idle");
    setResult(null);
    setSnippet("");
    document.getElementById("check")?.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth" });
    setTimeout(() => inputRef.current?.focus(), 300);
  }

  const busy = phase === "checking" || phase === "revealing";

  return (
    <>
      <header className="topbar">
        <a href="#check" className="brand"><span className="logo"><Icon name="shield" size={18} /></span>ScamCheck</a>
        <nav aria-label="Sections">
          <a href="#check">Check</a>
          <a href="#how">How it works</a>
          <a href="#types">Scam types</a>
          <a href="#help">Get help</a>
        </nav>
        <a className="pill helpline" href="tel:1930"><Icon name="phone" size={14} /> Lost money? 1930</a>
      </header>

      <main>
        <section id="check" className="hero">
          <div className="hero-left">
            <h1>Know before<br />you click.</h1>
            <p className="lead">
              Paste a suspicious SMS or WhatsApp message. We run {CHECKS.length} checks, show you every one,
              and you can ask what to do next.
            </p>
            <form className="panel composer" onSubmit={check}>
              <label htmlFor="message" className="sr-only">Message to check</label>
              <textarea id="message" ref={inputRef} value={text} rows={5} maxLength={MAX_CHARS}
                        placeholder="Paste the message here: English, हिंदी or Hinglish"
                        onChange={(e) => setText(e.target.value)}
                        onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) check(); }} />
              <div className="composer-row">
                <div className="chips">
                  {EXAMPLES.map((ex) => (
                    <button type="button" key={ex.label} className="chip" disabled={busy}
                            onClick={() => tryExample(ex.text)}>{ex.label}</button>
                  ))}
                </div>
                <button type="submit" className="btn" disabled={busy || !text.trim()}>
                  {busy ? "Checking…" : <>Check message <Icon name="arrow" size={18} /></>}
                </button>
              </div>
            </form>
            {error && <p className="note err" role="alert">{error}</p>}
            <p className="trust muted small">No sign-up · Phone numbers, UPI IDs and account digits are masked · {text.length}/{MAX_CHARS}</p>
          </div>
          <div className="hero-right" ref={resultRef}>
            <VerdictPanel phase={phase} progress={progress} revealed={revealed} result={result} snippet={snippet} />
          </div>
        </section>

        {result && (
          <>
            <Evidence signals={result.signals} revealed={revealed} />
            {phase === "done" && (
              <section className="next">
                <div className="panel steps">
                  <h3>What to do</h3>
                  <ol>{result.next_steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
                  {result.verdict === "scam" && (
                    <a className="callout" href="tel:1930">
                      <Icon name="phone" /> <span><strong>Lost money or shared details?</strong> Call 1930 now, then your bank.</span>
                    </a>
                  )}
                  <details>
                    <summary>How we checked</summary>
                    <p className="muted small">
                      {result.llm_used ? `AI explanation${result.cached ? " (from cache)" : ""}` : "Rule-based explanation"}
                      {" · "}{result.latency_ms} ms
                      {" · "}Message in {result.message_language.name}
                      {result.translation && <> · translated to English before classifying</>}
                    </p>
                    {result.translation && (
                      <p className="muted small"><strong>Translation:</strong> {result.translation}</p>
                    )}
                    <ol className="trace small">
                      {result.tool_calls.map((t, i) => (
                        <li key={i}>
                          <code>{t.name}</code>
                          {t.input?.source && ` (${t.input.source})`}
                          {t.input?.url && ` (${t.input.url})`}
                          {t.input?.scam_type && ` (${t.input.scam_type})`}
                          <span className="muted">
                            {" · "}{t.by === "app" ? "run by the app" : "chosen by the AI agent"}
                            {t.output?.error ? ` · error: ${t.output.error}` : ""}
                            {t.name === "detect_language" && t.output?.name && ` · ${t.output.name}, ${t.output.bert_supported ? "classifier knows it" : "classifier not trained on it"}`}
                            {t.name === "classify_message" && t.output?.label && ` · ${t.output.label} (${Math.round(t.output.confidence * 100)}%)`}
                            {t.name === "check_url" && t.output?.risk && ` · ${t.output.risk} risk`}
                          </span>
                        </li>
                      ))}
                    </ol>
                  </details>
                </div>
                <Chat result={result} />
              </section>
            )}
          </>
        )}

        <section className="stats-strip panel">
          <div>
            <span className="eyebrow">This week</span>
            <p className="stat-big">{stats ? sumValues(stats.last_7_days) : "—"} <span className="muted">messages checked</span></p>
            {stats?.top_scam_7_days && (
              <p className="muted small">Most common: <strong>{LABELS[stats.top_scam_7_days].name}</strong></p>
            )}
          </div>
          <Bars counts={stats?.last_7_days} />
        </section>

        <section id="how" className="section">
          <h2>{CHECKS.length} checks. Four things we look at.</h2>
          <div className="groups">
            {CHECK_GROUPS.map((g) => (
              <div key={g.title} className="panel group">
                <div className="group-head">
                  <span className="group-num">{g.checks.length}</span>
                  <div><h3>{g.title}</h3><span className="muted small">{g.note}</span></div>
                </div>
                <ul>
                  {g.checks.map(([name, desc]) => (
                    <li key={name}><strong>{name}</strong><span>{desc}</span></li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </section>

        <section id="types" className="section">
          <h2>Six scams we see every day.</h2>
          <div className="types">
            {SCAM_TYPES.map((t) => (
              <div key={t.key} className="panel type">
                <span className="type-icon"><Icon name={t.icon} /></span>
                <h3>{LABELS[t.key].name}</h3>
                <p className="muted">“{t.line}”</p>
                <button type="button" className="link-btn" disabled={busy} onClick={() => tryExample(t.example)}>
                  Try an example <Icon name="arrow" size={16} />
                </button>
              </div>
            ))}
          </div>
        </section>

        <section id="help" className="section help panel">
          <div>
            <h2>Already lost money?</h2>
            <p className="muted">Act fast. The sooner you report, the better the chance of stopping the payment.</p>
          </div>
          <ul className="help-list">
            <li><a href="tel:1930"><strong>Call 1930</strong></a><span>National Cyber Crime Helpline</span></li>
            <li><a href="https://cybercrime.gov.in" target="_blank" rel="noreferrer"><strong>cybercrime.gov.in</strong></a><span>File a complaint online</span></li>
            <li><a href="https://sancharsaathi.gov.in" target="_blank" rel="noreferrer"><strong>Sanchar Saathi (Chakshu)</strong></a><span>Report the fraud SMS, call or WhatsApp</span></li>
            <li><strong>Your bank</strong><span>Call the number on your card to block it</span></li>
          </ul>
        </section>
      </main>

      <footer className="footer muted small">
        Student project (TAPMI, AI for Management II). A demo, not a guarantee: when in doubt, don't click, don't pay, and verify with the official source.
      </footer>
    </>
  );
}

function sumValues(obj) {
  return obj ? Object.values(obj).reduce((a, b) => a + b, 0) : 0;
}

function Bars({ counts }) {
  const items = Object.keys(LABELS).filter((k) => k !== "genuine")
    .map((k) => ({ key: k, n: counts?.[k] ?? 0 }));
  const max = Math.max(1, ...items.map((i) => i.n));
  return (
    <div className="bars" aria-label="Scam checks this week by type">
      {items.map((i) => (
        <div key={i.key} className="bar-row">
          <span className="bar-label">{LABELS[i.key].short}</span>
          <span className="bar-track"><span className="bar-fill" style={{ width: `${(i.n / max) * 100}%` }} /></span>
          <span className="bar-n">{i.n}</span>
        </div>
      ))}
    </div>
  );
}
