import Icon from "./icons.jsx";

// Two columns: checks that looked fine, and warning signs. Every check is shown.
export default function Evidence({ signals, revealed }) {
  const shown = signals.slice(0, revealed);
  const fine = shown.filter((s) => s.status === "held");
  const warn = shown.filter((s) => s.status === "reacted");
  const skipped = shown.filter((s) => s.status === "skipped");

  return (
    <section className="evidence" aria-label="Evidence">
      <Column title="Warning signs" note="Checks that count against it" tone="reacted" items={warn} icon="alert" />
      <Column title="Looks fine" note="Checks it passed" tone="held" items={fine} icon="check"
              footer={skipped.length > 0 && `Skipped: ${skipped.map((s) => s.name).join(", ")}`} />
    </section>
  );
}

function Column({ title, note, tone, items, icon, footer }) {
  return (
    <div className={`panel ev-col ev-${tone}`}>
      <div className="ev-head">
        <span className={`ev-swatch ${tone}`} />
        <h3>{title}</h3>
        <span className="muted small">{note}</span>
        <span className="count">{items.length}</span>
      </div>
      <div className="ev-grid">
        {items.map((s) => (
          <div key={s.key} className="ev-tile appear">
            <span className={`ev-name ${tone}`}><Icon name={icon} size={16} /> {s.name}</span>
            <span className="ev-detail">{s.detail}</span>
          </div>
        ))}
        {items.length === 0 && <div className="ev-tile empty">None</div>}
      </div>
      {footer && <p className="muted small">{footer}</p>}
    </div>
  );
}
