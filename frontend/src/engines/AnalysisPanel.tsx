// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Engine analysis of the position shown in the Explorer. Runs only on request:
// every search is CPU time on a small machine, and an automatic analysis on
// each move would also compete with background jobs for the single engine slot.

import { useEffect, useState } from "react";

import { api } from "../services/api";
import { useSession } from "../services/session";
import type { AnalysisResult, Colour, Engine } from "../types/api";
import { formatCount, formatScore, limitLabel, whiteExpected } from "./logic";

interface Props {
  fen: string;
  turn: Colour;
  gameOver: boolean;
}

function EvalBar({ white }: { white: number | null }) {
  const pct = white === null ? 50 : Math.round(white * 1000) / 10;
  return (
    <div
      className="evalbar"
      role="meter"
      aria-label="White's expected score"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={pct}
    >
      <div className="evalbar__white" style={{ width: `${pct}%` }} />
    </div>
  );
}

export function AnalysisPanel(props: Props) {
  const { isStatic } = useSession();
  if (isStatic) {
    return (
      <p className="muted">
        Engine analysis runs in the local research lab, where Stockfish is installed by the lab administrator.
        Stockfish running in the browser is planned for this site; until it arrives, this board checks moves and
        positions without an engine and shows no evaluations.
      </p>
    );
  }
  return <EngineAnalysis {...props} />;
}

function EngineAnalysis({ fen, turn, gameOver }: Props) {
  const { isPublic, info } = useSession();
  const maxLines = isPublic ? (info?.limits?.analysis_max_lines ?? 1) : 5;
  const [engines, setEngines] = useState<Engine[] | null>(null);
  const [engineId, setEngineId] = useState("");
  const [profileId, setProfileId] = useState("");
  const [multipv, setMultipv] = useState(1);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    api
      .engines(controller.signal)
      .then((list) => {
        setEngines(list);
        const first = list[0];
        if (first) {
          setEngineId(first.id);
          setProfileId(first.profiles[0]?.id ?? "");
        }
      })
      .catch((err: unknown) => {
        if ((err as Error).name !== "AbortError") setEngines([]);
      });
    return () => controller.abort();
  }, []);

  // A result belongs to one position; clear it when the position changes.
  useEffect(() => {
    setResult(null);
    setError(null);
  }, [fen]);

  const engine = engines?.find((e) => e.id === engineId) ?? null;

  const run = () => {
    if (!engine) return;
    setRunning(true);
    setError(null);
    api
      .analyse(engine.id, { fen, profile_id: profileId || undefined, multipv })
      .then(setResult)
      .catch((err: unknown) => setError((err as Error).message))
      .finally(() => setRunning(false));
  };

  if (engines === null) return <p className="muted small">Loading engines…</p>;
  if (engines.length === 0) {
    return isPublic ? (
      <p className="muted small">No engine is available on this server at the moment.</p>
    ) : (
      <p className="muted small">
        No engine is registered. Install Stockfish, then register it on the <a href="#/engines">Engines</a> page.
      </p>
    );
  }

  const shown = result && result.fen.split(" ").slice(0, 4).join(" ") === fen.split(" ").slice(0, 4).join(" ");
  return (
    <div className="analysis">
      <div className="analysis__controls">
        {engines.length > 1 ? (
          <>
            <label className="sr-only" htmlFor="an-engine">
              Engine
            </label>
            <select
              id="an-engine"
              className="input select"
              value={engineId}
              onChange={(e) => {
                const next = engines.find((x) => x.id === e.target.value);
                setEngineId(e.target.value);
                setProfileId(next?.profiles[0]?.id ?? "");
              }}
            >
              {engines.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.display_name}
                </option>
              ))}
            </select>
          </>
        ) : null}
        <label className="sr-only" htmlFor="an-profile">
          Profile
        </label>
        <select
          id="an-profile"
          className="input select"
          value={profileId}
          onChange={(e) => setProfileId(e.target.value)}
        >
          {engine?.profiles.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}: {limitLabel(p.limit_type, p.limit_value)}
            </option>
          ))}
        </select>
        <label className="sr-only" htmlFor="an-lines">
          Lines
        </label>
        <select
          id="an-lines"
          className="input select"
          value={multipv}
          onChange={(e) => setMultipv(Number(e.target.value))}
        >
          {[1, 2, 3, 4, 5].filter((n) => n <= maxLines).map((n) => (
            <option key={n} value={n}>
              {n} {n === 1 ? "line" : "lines"}
            </option>
          ))}
        </select>
        <button type="button" className="button button--primary" disabled={running || gameOver} onClick={run}>
          {running ? "Analysing…" : "Analyse"}
        </button>
      </div>
      {gameOver ? <p className="muted small">The game is over in this position.</p> : null}
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
      {shown && result ? (
        <>
          <EvalBar white={result.lines[0] ? whiteExpected(result.lines[0], turn) : null} />
          <ol className="lines">
            {result.lines.map((line) => (
              <li key={line.multipv} className="line">
                <span className="line__score mono">{formatScore(line)}</span>
                <span className="line__pv mono">{line.pv_san.join(" ")}</span>
                <span className="line__meta mono muted">
                  d{line.depth}
                  {line.expected_score !== null ? ` · E ${line.expected_score.toFixed(3)}` : ""}
                </span>
              </li>
            ))}
          </ol>
          <p className="muted small">
            {result.engine.uci_id_name} · {limitLabel(result.limit.type, result.limit.value)} ·{" "}
            {formatCount(result.lines[0]?.nodes ?? 0)} nodes searched · {result.wall_ms} ms. Scores are from White's
            side; E is the expected score for the side to move
            {result.lines[0]?.wdl_source === "model_sf" ? " (estimated from the score)" : " (engine win/draw/loss)"}.
            Lines are ranked by the engine; each shows its own depth.
          </p>
          {[...result.notes, ...(result.reproducible ? [] : result.reproducibility_notes)].map((note) => (
            <p key={note} className="reason">
              {note}
            </p>
          ))}
        </>
      ) : null}
    </div>
  );
}
