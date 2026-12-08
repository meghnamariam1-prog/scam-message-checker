import { useEffect, useRef, useState } from "react";
import { SUGGESTIONS } from "./content.js";
import Icon from "./icons.jsx";

// Follow-up questions about the checked message, answered by the assistant.
export default function Chat({ result }) {
  const [turns, setTurns] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef(null);

  useEffect(() => { setTurns([]); setInput(""); }, [result.check_id]);
  useEffect(() => { endRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [turns, busy]);

  async function ask(question) {
    const q = question.trim();
    if (!q || busy) return;
    const history = turns.map(({ role, content }) => ({ role, content }));
    setTurns((t) => [...t, { role: "user", content: q }]);
    setInput("");
    setBusy(true);
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ check_id: result.check_id, question: q, history }),
      });
      if (!res.ok) throw new Error();
      const body = await res.json();
      setTurns((t) => [...t, { role: "assistant", content: body.answer }]);
    } catch {
      setTurns((t) => [...t, { role: "assistant", error: true,
        content: "Sorry, I couldn't answer just now. If you've lost money, call 1930 right away." }]);
    } finally {
      setBusy(false);
    }
  }

  const suggestions = SUGGESTIONS[result.verdict === "scam" ? "scam" : "safe"];

  return (
    <div className="panel chat">
      <div className="chat-head">
        <span className="vp-icon"><Icon name="sparkle" /></span>
        <div>
          <h3>Ask about this message</h3>
          <span className="muted small">Answers are about this message only. Personal numbers are masked.</span>
        </div>
      </div>

      <div className="chat-log" role="log" aria-live="polite">
        {turns.length === 0 && (
          <div className="bubble bot">
            {result.verdict === "scam"
              ? "This looks like a scam. Ask me anything about it, for example what to do if you've already clicked or paid."
              : "This looks okay. Ask me if anything about it still worries you."}
          </div>
        )}
        {turns.map((t, i) => (
          <div key={i} className={`bubble ${t.role === "user" ? "me" : "bot"} ${t.error ? "err" : ""}`}>
            {t.content}
          </div>
        ))}
        {busy && <div className="bubble bot typing"><span /><span /><span /></div>}
        <div ref={endRef} />
      </div>

      <div className="chips">
        {suggestions.map((s) => (
          <button key={s} type="button" className="chip" disabled={busy} onClick={() => ask(s)}>{s}</button>
        ))}
      </div>

      <form className="chat-input" onSubmit={(e) => { e.preventDefault(); ask(input); }}>
        <label htmlFor="chat-q" className="sr-only">Your question</label>
        <input id="chat-q" value={input} maxLength={500} placeholder="Type a question (English, हिंदी or Hinglish)"
               onChange={(e) => setInput(e.target.value)} disabled={busy} />
        <button type="submit" className="btn icon-btn" disabled={busy || !input.trim()} aria-label="Send">
          <Icon name="send" size={18} />
        </button>
      </form>
    </div>
  );
}
