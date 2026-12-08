import { useState } from "react";

const LABEL_NAMES = {
  genuine: "Looks genuine",
  kyc_update: "Fake KYC update",
  fake_bank: "Fake bank alert",
  fake_job: "Fake job offer",
  lottery: "Fake lottery or prize",
  parcel: "Fake parcel or courier fee",
  loan: "Fake loan offer",
};

// Made-up examples. No real numbers or links.
const EXAMPLES = [
  "Dear customer, your SBI account will be blocked today. Update KYC now at sbi-kyc-verify.top/login",
  "Aapka parcel customs mein ruka hai. Rs 49 fee bharein: bit.ly/parcel-fee",
  "Hi, are we still meeting for lunch tomorrow at 1?",
];

const MAX_CHARS = 2000;

export default function App() {
  const [text, setText] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function check(e) {
    e.preventDefault();
    if (!text.trim()) return;
    setLoading(true);
    setError("");
    setResult(null);
    try {
      const res = await fetch("/api/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (${res.status})`);
      }
      setResult(await res.json());
    } catch (err) {
      setError(err.message || "Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="page">
      <header>
        <h1>Scam Message Checker</h1>
        <p className="lead">
          Paste a suspicious SMS or WhatsApp message. Get a verdict, the warning signs and what to do next.
        </p>
      </header>

      <form onSubmit={check} className="card">
        <label htmlFor="message">Message</label>
        <textarea
          id="message"
          value={text}
          maxLength={MAX_CHARS}
          rows={6}
          placeholder="Paste the message here (English, Hindi or Hinglish)"
          onChange={(e) => setText(e.target.value)}
        />
        <div className="row">
          <span className="muted">{text.length} / {MAX_CHARS}</span>
          <button type="submit" disabled={loading || !text.trim()}>
            {loading ? "Checking…" : "Check message"}
          </button>
        </div>
        <div className="examples">
          <span className="muted">Try an example:</span>
          {EXAMPLES.map((ex, i) => (
            <button type="button" className="link" key={i} onClick={() => { setText(ex); setResult(null); }}>
              Example {i + 1}
            </button>
          ))}
        </div>
      </form>

      <section aria-live="polite">
        {error && <p className="card error" role="alert">{error}</p>}
        {result && <Result r={result} />}
      </section>

      <footer className="muted">
        Demo project. Don't paste real account numbers or OTPs. If you've lost money, call <strong>1930</strong> or
        report at <strong>cybercrime.gov.in</strong>.
      </footer>
    </main>
  );
}

function Result({ r }) {
  const scam = r.verdict === "scam";
  return (
    <div className="card result">
      <div className={`verdict ${scam ? "scam" : "safe"}`}>
        <span className="verdict-title">{scam ? "Likely a scam" : "Probably not a scam"}</span>
        <span>{LABEL_NAMES[r.label] ?? r.label} · {Math.round(r.confidence * 100)}% confidence</span>
      </div>

      {r.uncertain && (
        <p className="warning">
          Our checks don't fully agree on this one. Treat it with caution and don't act on it until you've verified it.
        </p>
      )}

      {r.summary && <p>{r.summary}</p>}

      {r.red_flags.length > 0 && (
        <>
          <h2>Warning signs</h2>
          <ul>{r.red_flags.map((f, i) => <li key={i}>{f}</li>)}</ul>
        </>
      )}

      <h2>What to do</h2>
      <ol>{r.next_steps.map((s, i) => <li key={i}>{s}</li>)}</ol>

      <details>
        <summary>How we checked</summary>
        <p className="muted">
          Classifier label: {r.label}
          {r.llm_used ? ` · Explanation by AI${r.cached ? " (cached)" : ""}` : " · Rule-based explanation"}
          {r.llm_label && r.llm_label !== r.label ? ` · AI suggested: ${r.llm_label}` : ""}
          {" · "}{r.latency_ms} ms
        </p>
        {r.tool_calls.length > 0 && (
          <ul className="tools">
            {r.tool_calls.map((t, i) => (
              <li key={i}>
                <code>{t.name}</code>
                {t.name === "check_url" && t.output?.domain ? ` ${t.output.domain}: ${t.output.risk} risk` : ""}
                {t.name === "lookup_reports" && t.output?.all_time !== undefined
                  ? ` ${t.output.scam_type}: ${t.output.all_time} reports so far` : ""}
              </li>
            ))}
          </ul>
        )}
      </details>
    </div>
  );
}
