// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The Myth Compiler's front door: a principle in plain words, mapped to a
// template by the documented vocabulary. Words outside the vocabulary are
// listed, never guessed.

import { type ReactNode, useState } from "react";

import { api } from "../services/api";
import type { ParseResult } from "../types/api";

function Highlighted({ result }: { result: ParseResult }) {
  const marks = [
    ...result.concepts.map((c) => ({ start: c.start, end: c.end, kind: "known" as const, title: c.definition })),
    ...result.unsupported.map((u) => ({
      start: u.start,
      end: u.end,
      kind: "unknown" as const,
      title: u.suggestions.length ? `Not in the vocabulary. Similar: ${u.suggestions.join(", ")}` : "Not in the vocabulary",
    })),
  ].sort((a, b) => a.start - b.start);
  const parts: ReactNode[] = [];
  let at = 0;
  marks.forEach((mark, index) => {
    if (mark.start < at) return;
    parts.push(result.text.slice(at, mark.start));
    parts.push(
      <mark key={index} className={`concept concept--${mark.kind}`} title={mark.title}>
        {result.text.slice(mark.start, mark.end)}
      </mark>,
    );
    at = mark.end;
  });
  parts.push(result.text.slice(at));
  return <p className="question">{parts}</p>;
}

export function QuestionPanel({
  onUse,
  initialText = "",
}: {
  onUse: (result: ParseResult) => void;
  initialText?: string;
}) {
  const [text, setText] = useState(initialText);
  const [result, setResult] = useState<ParseResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const compile = () => {
    setBusy(true);
    setError(null);
    api
      .parseQuestion(text.trim())
      .then(setResult)
      .catch((err: unknown) => setError((err as Error).message))
      .finally(() => setBusy(false));
  };

  return (
    <div className="card">
      <h2 className="card__title">Ask a question</h2>
      <p className="muted small">
        Write a chess principle as a question. Words the lab understands are underlined and matched to a test it can
        run; any it does not understand are listed so nothing is guessed.
      </p>
      <label className="sr-only" htmlFor="question">
        Question
      </label>
      <textarea
        id="question"
        className="input textarea"
        rows={2}
        maxLength={1000}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <div className="toolbar">
        <button type="button" className="button" disabled={busy || !text.trim()} onClick={compile}>
          {busy ? "Reading…" : "Read my question"}
        </button>
      </div>
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
      {result ? (
        <div className="compiled" aria-live="polite">
          <Highlighted result={result} />
          {result.template ? (
            <dl className="facts">
              <dt>Template</dt>
              <dd className="mono">{result.template}</dd>
              {Object.entries(result.parameters).map(([name, value]) => (
                <div key={name} className="facts__pair">
                  <dt>{name}</dt>
                  <dd className="mono">{String(value)}</dd>
                </div>
              ))}
            </dl>
          ) : null}
          {result.unsupported.length ? (
            <ul className="small unsupported">
              {result.unsupported.map((u) => (
                <li key={`${u.start}`}>
                  <span className="mono">“{u.phrase}”</span> is not in the vocabulary
                  {u.suggestions.length ? `; similar phrases: ${u.suggestions.join(", ")}` : ""}.
                </li>
              ))}
            </ul>
          ) : null}
          {result.messages.map((m) => (
            <p key={m} className="small muted">
              {m}
            </p>
          ))}
          {result.template ? (
            <button type="button" className="button button--primary" onClick={() => onUse(result)}>
              Build this experiment
            </button>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
