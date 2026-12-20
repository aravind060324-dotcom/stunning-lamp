import { useEffect, useMemo, useState } from "react";
import type { PulsePayload } from "./types";
import "./App.css";

function formatWeek(weekOf: string) {
  const date = new Date(`${weekOf}T00:00:00`);
  if (Number.isNaN(date.getTime())) return weekOf;
  return new Intl.DateTimeFormat("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(date);
}

function themeLabel(themes: PulsePayload["pulse"]["top_themes"], id: string) {
  return themes.find((theme) => theme.id === id)?.label ?? id;
}

export default function App() {
  const [data, setData] = useState<PulsePayload | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    fetch("/pulse.json")
      .then(async (response) => {
        if (!response.ok) throw new Error(`Could not load pulse (${response.status})`);
        return response.json() as Promise<PulsePayload>;
      })
      .then((payload) => {
        if (!cancelled) setData(payload);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load pulse");
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const maxSignal = useMemo(() => {
    if (!data) return 1;
    return Math.max(...data.pulse.top_themes.map((theme) => theme.signal), 1);
  }, [data]);

  if (error) {
    return (
      <div className="state-block error">
        <p>{error}</p>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="state-block">
        <div className="spinner" aria-hidden="true" />
        <p>Loading weekly pulse…</p>
      </div>
    );
  }

  const { pulse, meta, generated_at } = data;
  const generated = new Date(generated_at);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand-mark">
          <span className="brand-dot" aria-hidden="true" />
          Groww Review Pulse
        </div>
        <div className="meta-chip">Week of {formatWeek(pulse.week_of)}</div>
      </header>

      <section className="hero">
        <p className="eyebrow">Weekly store feedback</p>
        <h1>What Groww users said this week</h1>
        <p className="hero-lede">
          A one-page scan of Play Store themes, verbatim quotes, and three concrete next
          steps for product, growth, and support.
        </p>
        <div className="hero-actions">
          {pulse.doc_url ? (
            <a className="btn btn-primary" href={pulse.doc_url} target="_blank" rel="noreferrer">
              Open Google Doc
            </a>
          ) : (
            <button className="btn btn-primary" type="button" disabled>
              Doc pending publish
            </button>
          )}
          <a className="btn btn-ghost" href="#actions">
            Jump to actions
          </a>
        </div>
      </section>

      <div className="stats">
        <div className="stat">
          <span className="stat-label">Top themes</span>
          <span className="stat-value">{pulse.top_themes.length}</span>
        </div>
        <div className="stat">
          <span className="stat-label">User quotes</span>
          <span className="stat-value">{pulse.quotes.length}</span>
        </div>
        <div className="stat">
          <span className="stat-label">Word budget</span>
          <span className="stat-value">
            {meta.word_count ?? "—"}
            <span style={{ color: "var(--muted)", fontSize: "0.85rem", fontWeight: 500 }}>
              {" "}
              / {meta.max_words ?? 250}
            </span>
          </span>
        </div>
      </div>

      <section className="section" aria-labelledby="themes-heading">
        <div className="section-head">
          <h2 id="themes-heading">Top themes</h2>
          <p>Ranked by signal from the latest review window</p>
        </div>
        <div className="theme-list">
          {pulse.top_themes.map((theme) => (
            <div className="theme-row" key={theme.id}>
              <div className="theme-label">{theme.label}</div>
              <div className="theme-bar" aria-hidden="true">
                <span style={{ width: `${(theme.signal / maxSignal) * 100}%` }} />
              </div>
              <div className="theme-signal">
                signal {theme.signal}
                {theme.review_count != null ? ` · ${theme.review_count} reviews` : ""}
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="section" aria-labelledby="quotes-heading">
        <div className="section-head">
          <h2 id="quotes-heading">User quotes</h2>
          <p>Verbatim snippets — no invented wording</p>
        </div>
        <div className="quote-grid">
          {pulse.quotes.map((quote) => (
            <blockquote className="quote" key={quote.review_id}>
              <p>“{quote.text}”</p>
              <footer>{themeLabel(pulse.top_themes, quote.theme_id)}</footer>
            </blockquote>
          ))}
        </div>
      </section>

      <section className="section" id="actions" aria-labelledby="actions-heading">
        <div className="section-head">
          <h2 id="actions-heading">Action ideas</h2>
          <p>Three next steps grounded in the themes</p>
        </div>
        <div className="action-list">
          {pulse.actions.map((action) => (
            <div className="action" key={`${action.theme_id}-${action.text.slice(0, 24)}`}>
              <p>{action.text}</p>
            </div>
          ))}
        </div>
      </section>

      <footer className="footer">
        <span>
          Generated{" "}
          {Number.isNaN(generated.getTime())
            ? generated_at
            : generated.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}
        </span>
        <span>Anonymous quotes · public Play Store export only</span>
      </footer>
    </div>
  );
}
