// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Game review on the analysis board: Stockfish runs in this browser, in a Web
// Worker, and evaluates every position of the game. Nothing is sent to a
// server. The engine is downloaded only when a review starts.

import { useEffect, useRef, useState } from "react";

import { MiniBoard } from "../experiments/MiniBoard";
import { recordReview } from "../learning/store";
import type { PlayedMove } from "../types/api";
import {
  ENGINE_DOWNLOAD_BYTES,
  EngineError,
  type SearchResult,
  UciEngine,
  browserCanRunEngine,
  browserWorkerFactory,
  type WorkerFactory,
} from "./engine";
import { EvalGraph } from "./EvalGraph";
import { explainMove } from "./explain";
import { LABELS, SYMBOLS, formatScore, judgementText, moveNumber, positionText } from "./format";
import { PRESETS, PRESET_ORDER, type PresetId, deviceProfile, estimateSeconds, formatDuration } from "./presets";
import { type Alternative, type GameReview, type PvMove, reviewGame } from "./review";

/** Results kept while the page is open, so a second review of the same positions is instant. */
const CACHE = new Map<string, SearchResult>();
const CACHE_LIMIT = 4000;

/** Forget cached engine results (tests use this so scripted engines do not leak between cases). */
export function clearReviewCache(): void {
  CACHE.clear();
}

type Phase =
  | { kind: "idle" }
  | { kind: "running"; done: number; total: number; paused: boolean }
  | { kind: "done" }
  | { kind: "error"; message: string };

interface Props {
  startFen: string;
  moves: PlayedMove[];
  cursor: number;
  onSelect: (ply: number) => void;
  /** Reports the review for the current game (or null) so the board and move list can show it. */
  onReview: (review: GameReview | null) => void;
  /** "White vs Black" from the PGN, for the review history. */
  title?: string | null;
  /** For tests: a stand-in for the engine worker. */
  workerFactory?: WorkerFactory;
}

function sameGame(review: GameReview | null, startFen: string, moves: PlayedMove[]): boolean {
  return review !== null && review.startFen === startFen && review.uci.join(" ") === moves.map((m) => m.uci).join(" ");
}

function whenVisible(): Promise<void> {
  if (typeof document === "undefined" || document.visibilityState !== "hidden") return Promise.resolve();
  return new Promise((resolve) => {
    const onChange = () => {
      if (document.visibilityState !== "hidden") {
        document.removeEventListener("visibilitychange", onChange);
        resolve();
      }
    };
    document.addEventListener("visibilitychange", onChange);
  });
}

function megabytes(bytes: number): string {
  return `${(bytes / 1_000_000).toFixed(1)} MB`;
}

function Line({
  alternative,
  onPreview,
  active,
  played = null,
}: {
  alternative: Alternative;
  onPreview: (move: PvMove, label: string) => void;
  active: string | null;
  /** The move actually played, so its line can be marked. */
  played?: string | null;
}) {
  return (
    <li className={`review__line${alternative.rank === 1 ? " review__line--best" : ""}`}>
      <span className="review__score mono">{formatScore(alternative.score)}</span>
      <span className="review__pv">
        {alternative.moves.map((move, index) => {
          const key = `${alternative.rank}-${index}`;
          return (
            <button
              key={key}
              type="button"
              className={`move${index === 0 ? " move--lead" : ""}${active === `${move.fen}` ? " move--current" : ""}`}
              onClick={() =>
                onPreview(
                  move,
                  alternative.moves
                    .slice(0, index + 1)
                    .map((m) => m.san)
                    .join(" "),
                )
              }
            >
              {move.san}
            </button>
          );
        })}
        {played && alternative.moves[0]?.uci === played ? <span className="review__played">played</span> : null}
      </span>
    </li>
  );
}

export function ReviewPanel({ startFen, moves, cursor, onSelect, onReview, title = null, workerFactory }: Props) {
  const device = useRef(deviceProfile()).current;
  const [presetId, setPresetId] = useState<PresetId>(device.defaultPreset);
  const [review, setReview] = useState<GameReview | null>(null);
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const [preview, setPreview] = useState<{ fen: string; label: string } | null>(null);
  const engineRef = useRef<UciEngine | null>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const supported = workerFactory !== undefined || browserCanRunEngine();

  const current = sameGame(review, startFen, moves) ? review : null;
  useEffect(() => onReview(current), [current, onReview]);

  // Stop and release the engine when the page closes.
  useEffect(
    () => () => {
      controllerRef.current?.abort();
      engineRef.current?.dispose();
    },
    [],
  );

  // The preview belongs to one position; moving through the game closes it.
  useEffect(() => setPreview(null), [cursor, current]);

  const preset = PRESETS[presetId];
  const positions = moves.length + 1;

  const start = async () => {
    const controller = new AbortController();
    controllerRef.current = controller;
    setPreview(null);
    setPhase({ kind: "running", done: 0, total: positions, paused: false });
    const engine =
      engineRef.current ?? new UciEngine(workerFactory ?? browserWorkerFactory(), { hashMb: device.hashMb });
    engineRef.current = engine;
    if (CACHE.size > CACHE_LIMIT) CACHE.clear();
    try {
      await engine.newGame();
      const result = await reviewGame(
        startFen,
        moves,
        (position, limits, signal) => engine.search(position, limits, signal),
        {
          limits: { depth: preset.depth, movetimeMs: preset.movetimeMs, multipv: preset.multipv },
          signal: controller.signal,
          cache: CACHE,
          whenAllowed: async () => {
            if (document.visibilityState === "hidden") {
              setPhase((p) => (p.kind === "running" ? { ...p, paused: true } : p));
              await whenVisible();
              setPhase((p) => (p.kind === "running" ? { ...p, paused: false } : p));
            }
          },
          onProgress: (done, total, partial) => {
            setReview(partial);
            setPhase({ kind: "running", done, total, paused: false });
          },
        },
      );
      setReview(result);
      setPhase({ kind: "done" });
      // Single positions are analysed here too, but only games go into the review history.
      if (result.complete && result.uci.length > 0) {
        const side = (k: "white" | "black") => ({
          inaccuracies: result.summary[k].inaccuracies,
          mistakes: result.summary[k].mistakes,
          blunders: result.summary[k].blunders,
          acpl: result.summary[k].acpl === null ? null : Math.round(result.summary[k].acpl),
        });
        recordReview({
          title,
          startFen: result.startFen,
          moves: result.uci,
          white: side("white"),
          black: side("black"),
        });
      }
    } catch (error) {
      if ((error as Error).name === "AbortError") {
        setPhase({ kind: "idle" });
      } else {
        const message =
          error instanceof EngineError ? error.message : `The review stopped: ${(error as Error).message}`;
        setPhase({ kind: "error", message });
      }
    } finally {
      if (controllerRef.current === controller) controllerRef.current = null;
    }
  };

  const cancel = () => controllerRef.current?.abort();
  const running = phase.kind === "running";

  if (!supported) {
    return <p className="muted">This browser cannot run the engine (it needs Web Workers and WebAssembly).</p>;
  }

  const position = current?.positions[cursor];
  const moveReview = current?.moves.find((m) => m.ply === cursor);
  const before = cursor > 0 ? current?.positions[cursor - 1] : undefined;
  const betterOptions =
    moveReview && moveReview.classification !== "best" && moveReview.classification !== "forced"
      ? (before?.alternatives ?? [])
      : [];
  const explanation = moveReview && before && position ? explainMove(moveReview, before, position) : null;
  const showPreview = (move: PvMove, label: string) => setPreview({ fen: move.fen, label });

  return (
    <div className="review">
      <p className="muted small">
        Stockfish runs in this browser and checks every position of the game; nothing is sent anywhere. Engine
        evaluations are estimates at a limited depth.
      </p>

      <fieldset className="review__presets" disabled={running}>
        <legend className="label">Depth</legend>
        {PRESET_ORDER.map((id) => (
          <label key={id} className="review__preset">
            <input
              type="radio"
              name="review-preset"
              value={id}
              checked={presetId === id}
              onChange={() => setPresetId(id)}
            />
            <span>
              <strong>{PRESETS[id].label}</strong>
              <span className="muted small"> {PRESETS[id].description}</span>
            </span>
          </label>
        ))}
      </fieldset>

      <div className="field-row">
        {running ? (
          <button type="button" className="button" onClick={cancel}>
            Cancel review
          </button>
        ) : (
          <button type="button" className="button button--primary" onClick={() => void start()}>
            {moves.length ? (current ? "Review again" : "Review game") : "Analyse position"}
          </button>
        )}
        <span className="muted small">
          {positions} position{positions === 1 ? "" : "s"}, up to {formatDuration(estimateSeconds(positions, preset))}
          {engineRef.current ? "" : `; first use downloads the engine (${megabytes(ENGINE_DOWNLOAD_BYTES)})`}
        </span>
      </div>

      {phase.kind === "running" ? (
        <div className="review__progress" role="status">
          <progress max={Math.max(phase.total, 1)} value={phase.done} aria-label="Review progress" />
          <span className="small">
            {phase.paused
              ? "Paused while this tab is hidden."
              : phase.done === 0
                ? "Starting the engine…"
                : `Analysed ${phase.done} of ${phase.total} positions`}
          </span>
        </div>
      ) : null}
      {phase.kind === "error" ? (
        <div className="notice notice--error" role="alert">
          <p>{phase.message}</p>
        </div>
      ) : null}
      {review && !current && !running ? (
        <p className="muted small" role="status">
          The game has changed since the last review.
        </p>
      ) : null}

      {current ? (
        <>
          <EvalGraph review={current} cursor={cursor} onSelect={onSelect} />

          <table className="review__summary">
            <caption>Summary</caption>
            <thead>
              <tr>
                <th scope="col">Side</th>
                <th scope="col">{SYMBOLS.inaccuracy} Inaccuracies</th>
                <th scope="col">{SYMBOLS.mistake} Mistakes</th>
                <th scope="col">{SYMBOLS.blunder} Blunders</th>
                <th scope="col">Missed wins</th>
                <th scope="col">
                  <abbr title="Average centipawn loss">ACPL</abbr>
                </th>
              </tr>
            </thead>
            <tbody>
              {(["white", "black"] as const).map((side) => {
                const s = current.summary[side];
                return (
                  <tr key={side}>
                    <th scope="row">{side === "white" ? "White" : "Black"}</th>
                    <td>{s.inaccuracies}</td>
                    <td>{s.mistakes}</td>
                    <td>{s.blunders}</td>
                    <td>{s.missed}</td>
                    <td>{s.acpl ?? "–"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>

          <div className="review__detail" aria-live="polite">
            {position ? (
              <>
                <h3 className="section__subtitle">
                  {cursor === 0
                    ? "Start position"
                    : `${before ? moveNumber(before) : ""} ${moves[cursor - 1]?.san ?? ""}`}
                  <span className="review__eval mono">{positionText(position)}</span>
                </h3>
                {moveReview ? (
                  <p className={`review__judgement review__judgement--${moveReview.classification}`}>
                    {SYMBOLS[moveReview.classification] ? (
                      <span className={`mark-chip mark-chip--${moveReview.classification}`} aria-hidden="true">
                        {SYMBOLS[moveReview.classification]}
                      </span>
                    ) : null}
                    {judgementText(moveReview)}.
                    {!explanation && moveReview.best && moveReview.classification !== "best"
                      ? ` Best was ${moveReview.best.san}.`
                      : ""}
                    {moveReview.missed === "mate" ? " A forced mate was available." : ""}
                    {moveReview.missed === "win" ? " A winning continuation was missed." : ""}
                  </p>
                ) : cursor > 0 && !position.terminal ? (
                  <p className="muted small">Not analysed yet.</p>
                ) : null}

                {explanation && before ? (
                  <div className={`review__compare review__compare--${moveReview?.classification ?? "mistake"}`}>
                    <dl className="review__compare-moves">
                      <div className="review__compare-row review__compare-row--played">
                        <dt>Played</dt>
                        <dd>
                          {moveNumber(before)} {explanation.played.san}
                        </dd>
                        <dd className="mono">{explanation.played.evaluation}</dd>
                      </div>
                      {explanation.best ? (
                        <div className="review__compare-row review__compare-row--best">
                          <dt>Best</dt>
                          <dd>
                            <button
                              type="button"
                              className="review__compare-move"
                              aria-label={`Preview the position after ${explanation.best.move.san}`}
                              onClick={() =>
                                explanation.best && showPreview(explanation.best.move, explanation.best.move.san)
                              }
                            >
                              {moveNumber(before)} {explanation.best.move.san}
                            </button>
                          </dd>
                          <dd className="mono">{explanation.best.evaluation}</dd>
                        </div>
                      ) : null}
                    </dl>
                    <p className="review__reason">
                      <strong>Why: </strong>
                      {explanation.reason}
                    </p>
                    <p className="muted small">
                      Scores are from White's side: plus favours White, minus favours Black.
                    </p>
                  </div>
                ) : null}

                {betterOptions.length || position.alternatives.length ? (
                  <p className="review__hint small">Tap or click any move in a line to see the position it reaches.</p>
                ) : null}
                {betterOptions.length ? (
                  <>
                    <p className="label">Better options at this move</p>
                    <ol className="review__lines">
                      {betterOptions.map((a) => (
                        <Line
                          key={a.rank}
                          alternative={a}
                          played={moveReview?.uci ?? null}
                          active={preview?.fen ?? null}
                          onPreview={showPreview}
                        />
                      ))}
                    </ol>
                  </>
                ) : null}
                {position.alternatives.length ? (
                  <>
                    <p className="label">Engine lines from this position</p>
                    <ol className="review__lines">
                      {position.alternatives.map((a) => (
                        <Line key={a.rank} alternative={a} active={preview?.fen ?? null} onPreview={showPreview} />
                      ))}
                    </ol>
                    <p className="muted small">Engine depth {position.depth}.</p>
                  </>
                ) : null}
                {preview ? (
                  <div className="review__preview">
                    <MiniBoard
                      id="review-preview"
                      fen={preview.fen}
                      label={preview.label}
                      caption="Position in the engine line"
                    />
                    <button type="button" className="button" onClick={() => setPreview(null)}>
                      Close preview
                    </button>
                  </div>
                ) : null}
              </>
            ) : null}
          </div>
          {phase.kind === "done" ? (
            <p className="muted small">
              Moves are marked by the share of their expected score they gave away: {SYMBOLS.inaccuracy}{" "}
              {LABELS.inaccuracy.toLowerCase()} from 8%, {SYMBOLS.mistake} {LABELS.mistake.toLowerCase()} from 15%,{" "}
              {SYMBOLS.blunder} {LABELS.blunder.toLowerCase()} from 25%.
            </p>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
