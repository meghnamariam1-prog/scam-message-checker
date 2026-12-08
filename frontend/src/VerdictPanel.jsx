import { CHECKS, LABELS, SCALE } from "./content.js";
import Icon from "./icons.jsx";

// The right-hand card: 5-step scale with a marker, one dot per check, and the
// verdict (or live progress while a check is running).
export default function VerdictPanel({ phase, progress, revealed, result, snippet }) {
  const step = result && phase === "done" ? result.scale.step : null;
  const signals = result ? result.signals : [];
  const markerLeft = step === null ? null : `${step * 20 + 10}%`;

  const doneCount = phase === "checking" ? progress : phase === "idle" ? 0 : revealed;
  const current = phase === "checking" ? CHECKS[Math.min(progress, CHECKS.length - 1)] : null;
  const next = phase === "checking" ? CHECKS.slice(progress + 1, progress + 3).map((c) => c.name) : [];

  return (
    <div className="panel verdict-panel" aria-live="polite">
      <div className="vp-head">
        <span className="vp-icon"><Icon name="chat" /></span>
        <div className="vp-title">
          <span className="eyebrow">{phase === "idle" ? "Ready" : phase === "done" ? "Checked" : "Checking"}</span>
          <span className="vp-snippet">{snippet || "Paste a message to start"}</span>
        </div>
        {result?.uncertain && phase === "done" && <span className="pill warn">Mixed signals</span>}
      </div>

      <div className="scale" role="img"
           aria-label={step === null ? "Verdict scale" : `Verdict: ${SCALE[step].label}`}>
        {markerLeft && (
          <div className="marker" style={{ left: markerLeft }}>
            <span className="marker-tag">{SCALE[step].label}</span>
          </div>
        )}
        <div className="scale-bar">
          {SCALE.map((s, i) => (
            <span key={s.key} className={`seg seg-${i} ${step === i ? "on" : ""}`} />
          ))}
        </div>
        <div className="scale-labels">
          {SCALE.map((s, i) => (
            <span key={s.key} className={step === i ? "on" : ""}>{s.label}</span>
          ))}
        </div>
      </div>

      <div className="dots" aria-hidden="true">
        {CHECKS.map((c, i) => {
          let cls = "dot";
          if (phase === "checking") cls += i < progress ? " busy-done" : i === progress ? " busy" : "";
          else if (i < doneCount && signals[i]) cls += ` ${signals[i].status}`;
          return <span key={c.key} className={cls} title={c.name} />;
        })}
        <span className="dots-count">{Math.min(doneCount, CHECKS.length)} of {CHECKS.length} checks</span>
      </div>

      <div className="vp-body">
        {phase === "idle" && (
          <div className="vp-idle">
            <p className="vp-big">One plain answer.</p>
            <p className="muted">We run {CHECKS.length} checks on the message, show you each one, and you can ask follow-up questions.</p>
          </div>
        )}
        {phase === "checking" && current && (
          <div className="vp-progress">
            <span className="spinner" />
            <div>
              <span className="eyebrow">Now checking</span>
              <p className="vp-big">{current.name}</p>
              {next.length > 0 && <span className="muted">Then {next.join(", ")}</span>}
            </div>
          </div>
        )}
        {phase === "revealing" && <p className="muted">Sorting the evidence…</p>}
        {phase === "done" && result && (
          <div className={`vp-result tone-${result.verdict}`}>
            <span className="eyebrow">Verdict</span>
            <p className="vp-verdict">{SCALE[step].label}</p>
            <p className="vp-type">
              {LABELS[result.label]?.name ?? result.label} · {Math.round(result.confidence * 100)}% confidence
            </p>
            {result.summary && <p className="vp-summary">{result.summary}</p>}
            {result.uncertain && (
              <p className="note warn">Our two reads don't fully agree. Treat it with caution until you've verified it.</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
