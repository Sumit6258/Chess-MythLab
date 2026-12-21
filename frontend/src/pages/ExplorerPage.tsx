// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Position explorer: the Specimen Board with move history, FEN and PGN tools,
// the game review and the feature card. Every position shown was validated by
// the board service: the server in the local lab, the browser rules (built on
// chess.js) on the public site. The game review runs Stockfish in the browser
// in both.

import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";

import { SYMBOLS, LABELS } from "../analysis/format";
import { MarkLegend } from "../analysis/MarkLegend";
import { ReviewPanel } from "../analysis/ReviewPanel";
import type { GameReview } from "../analysis/review";
import { type MoveMark, MoveList } from "../chessboard/MoveList";
import { SpecimenBoard } from "../chessboard/SpecimenBoard";
import { currentFen, gameReducer, initialGame, lastMove, movesToCursor, positionKey } from "../chessboard/game";
import { boardService } from "../board/service";
import { FeaturesCard } from "../components/FeaturesCard";
import { AnalysisPanel } from "../engines/AnalysisPanel";
import { ApiError } from "../services/api";
import { CopyLinkButton } from "../links/CopyLinkButton";
import { GameLinkLoader } from "../links/GameLinkLoader";
import { explorerRoute } from "../links/gameLinks";
import { ChessComGamePicker } from "../sources/ChessComGamePicker";
import type { BoardState, Colour, FeaturesResponse, FenProblem } from "../types/api";

interface Notice {
  kind: "error" | "info";
  message: string;
  problems?: FenProblem[];
}

function describeError(error: unknown): Notice {
  if (error instanceof ApiError) {
    return { kind: "error", message: error.message, problems: error.detail.problems };
  }
  return { kind: "error", message: (error as Error).message };
}

function statusLine(state: BoardState): string {
  if (state.outcome) {
    const reason = state.outcome.termination.replaceAll("_", " ");
    return `Game over: ${state.outcome.result} (${reason})`;
  }
  const side = state.turn === "white" ? "White" : "Black";
  const extras = [
    state.in_check ? "in check" : null,
    state.can_claim_threefold ? "threefold repetition can be claimed" : null,
    state.can_claim_fifty_moves ? "fifty-move rule can be claimed" : null,
  ].filter(Boolean);
  return `${side} to move${extras.length ? `, ${extras.join(", ")}` : ""}`;
}

/** "White vs Black" from a PGN's tags, for the review history; null when the tags are missing. */
export function titleFromPgn(pgn: string): string | null {
  const tag = (name: string) => new RegExp(`\\[${name} "([^"\\]]{1,60})"\\]`).exec(pgn)?.[1]?.trim();
  const white = tag("White");
  const black = tag("Black");
  if (!white || !black || white === "?" || black === "?") return null;
  return `${white} vs ${black}`;
}

export function ExplorerPage({
  initialFen = null,
  initialMoves = [],
  initialPly = null,
}: {
  initialFen?: string | null;
  initialMoves?: string[];
  /** The ply a shared link opens at (the end of the game when absent). */
  initialPly?: number | null;
}) {
  const board = boardService();
  const [review, setReview] = useState<GameReview | null>(null);
  const [gameTitle, setGameTitle] = useState<string | null>(null);
  const pgnBox = useRef<HTMLTextAreaElement | null>(null);
  const [showBest, setShowBest] = useState(true);
  const [game, dispatch] = useReducer(gameReducer, initialGame);
  const [view, setView] = useState<{ key: string; state: BoardState } | null>(null);
  const [features, setFeatures] = useState<FeaturesResponse | null>(null);
  const [orientation, setOrientation] = useState<Colour>("white");
  const [fenInput, setFenInput] = useState("");
  const [pgnText, setPgnText] = useState("");
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);

  const prefix = movesToCursor(game);
  const key = positionKey(game.startFen, prefix);
  const fen = currentFen(game);

  // Review marks for the move list and the engine's best move for the board.
  const marks = useMemo(() => {
    const out: Record<number, MoveMark> = {};
    for (const m of review?.moves ?? []) {
      const symbol = SYMBOLS[m.classification];
      if (symbol) out[m.ply] = { symbol, label: LABELS[m.classification].toLowerCase(), kind: m.classification };
    }
    return out;
  }, [review]);
  const bestHere = review?.positions[game.cursor]?.alternatives[0]?.moves[0];
  const arrows = showBest && bestHere ? [{ from: bestHere.uci.slice(0, 2), to: bestHere.uci.slice(2, 4) }] : [];
  const selectPly = useCallback((ply: number) => dispatch({ type: "goto", ply }), []);
  const state = view?.key === key ? view.state : null;

  // Fetch the authoritative state whenever the shown position changes.
  useEffect(() => {
    if (view?.key === key) return;
    const controller = new AbortController();
    board
      .boardState(game.startFen, prefix, controller.signal)
      .then((res) => setView({ key, state: res.state }))
      .catch((error: unknown) => {
        if ((error as Error).name !== "AbortError") setNotice(describeError(error));
      });
    return () => controller.abort();
    // `key` encodes the start position and every move in `prefix`, so it is
    // the complete dependency; listing the array itself would refetch on
    // every render because it is a new array each time.
  }, [key]);

  useEffect(() => {
    const controller = new AbortController();
    setFeatures(null);
    if (!board.features) return;
    board
      .features(fen, controller.signal)
      .then(setFeatures)
      .catch((error: unknown) => {
        if ((error as Error).name !== "AbortError") setNotice(describeError(error));
      });
    return () => controller.abort();
  }, [fen, board]);

  const playMove = useCallback(
    async (uci: string) => {
      const moves = [...prefix, uci];
      try {
        setBusy(true);
        const res = await board.boardState(game.startFen, moves);
        dispatch({ type: "played", moves: res.moves });
        setGameTitle(null); // the line is no longer the game that was loaded
        setView({ key: positionKey(res.start_fen, moves), state: res.state });
        setNotice(null);
      } catch (error) {
        setNotice(describeError(error));
      } finally {
        setBusy(false);
      }
    },
    [board, game.startFen, prefix],
  );

  // A link such as #/explorer?fen=...&moves=... opens that position (and the
  // moves after it, as from a practice game) once, validated by the board service.
  const linkedMoves = initialMoves.join(",");
  useEffect(() => {
    if (!initialFen) return;
    const controller = new AbortController();
    const moves = linkedMoves ? linkedMoves.split(",") : [];
    board
      .boardState(initialFen, moves, controller.signal)
      .then((res) => {
        dispatch({ type: "load", startFen: res.start_fen, moves: res.moves });
        setView({ key: positionKey(res.start_fen, moves), state: res.state });
        if (initialPly !== null && initialPly < res.moves.length) dispatch({ type: "goto", ply: initialPly });
      })
      .catch((error: unknown) => {
        if ((error as Error).name !== "AbortError") setNotice(describeError(error));
      });
    return () => controller.abort();
  }, [initialFen, linkedMoves, board]);

  // Arrow keys step through the game when focus is not in a text field.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "TEXTAREA"].includes(target.tagName)) return;
      if (event.key === "ArrowLeft") dispatch({ type: "step", delta: -1 });
      if (event.key === "ArrowRight") dispatch({ type: "step", delta: 1 });
      if (event.key === "Home") dispatch({ type: "goto", ply: 0 });
      if (event.key === "End") dispatch({ type: "goto", ply: Number.MAX_SAFE_INTEGER });
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const loadFen = async () => {
    try {
      const res = await board.boardState(fenInput, []);
      dispatch({ type: "load", startFen: res.start_fen, moves: [] });
      setGameTitle(null);
      setView({ key: positionKey(res.start_fen, []), state: res.state });
      setNotice({ kind: "info", message: "Position loaded." });
    } catch (error) {
      setNotice(describeError(error));
    }
  };

  const importPgn = async (text = pgnText, ply: number | null = null) => {
    try {
      const res = await board.importPgn(text);
      dispatch({ type: "load", startFen: res.start_fen, moves: res.moves });
      if (ply !== null && ply < res.moves.length) dispatch({ type: "goto", ply });
      setGameTitle(titleFromPgn(text));
      setView({
        key: positionKey(
          res.start_fen,
          res.moves.map((m) => m.uci),
        ),
        state: res.state,
      });
      const notes = [
        `Imported ${res.moves.length} plies.`,
        res.has_variations ? "Variations were ignored; only the main line is shown." : null,
        res.errors.length ? `The PGN contained errors: ${res.errors.join("; ")}` : null,
      ].filter(Boolean);
      setNotice({ kind: res.errors.length ? "error" : "info", message: notes.join(" ") });
    } catch (error) {
      setNotice(describeError(error));
    }
  };

  const exportPgn = async () => {
    try {
      const res = await board.exportPgn(
        game.startFen,
        game.moves.map((m) => m.uci),
      );
      setPgnText(res.pgn);
      const url = URL.createObjectURL(new Blob([res.pgn], { type: "application/x-chess-pgn" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = "chess-mythlab-game.pgn";
      link.click();
      URL.revokeObjectURL(url);
      setNotice({ kind: "info", message: "PGN exported." });
    } catch (error) {
      setNotice(describeError(error));
    }
  };

  const copyFen = async () => {
    try {
      await navigator.clipboard.writeText(fen);
      setNotice({ kind: "info", message: "FEN copied to the clipboard." });
    } catch {
      setNotice({ kind: "error", message: "The browser did not allow clipboard access." });
    }
  };

  return (
    <div className="explorer">
      <header className="explorer__intro">
        <h1 className="page__title">Analysis board</h1>
        <p className="muted">
          {board.features
            ? "Make moves for both sides, load a position or a whole game, and ask Stockfish for its view when ready."
            : "Make moves for both sides and load a position or a whole game. Moves are checked in the browser."}
        </p>
      </header>
      <section className="explorer__board" aria-label="Board">
        <SpecimenBoard
          fen={state?.fen ?? fen}
          turn={state?.turn ?? "white"}
          legalMoves={state?.legal_moves ?? []}
          lastMove={lastMove(game)}
          checkSquare={state?.check_square ?? null}
          arrows={arrows}
          orientation={orientation}
          disabled={!state || busy}
          onMove={(uci) => void playMove(uci)}
        />
        <p className="status" role="status">
          {state ? statusLine(state) : "Loading position…"}
        </p>
        {arrows.length && bestHere ? (
          <p className="arrow-note small">
            <span className="arrow-note__swatch" aria-hidden="true" />
            Blue arrow: the engine's best move here, {bestHere.san}.
          </p>
        ) : null}
        <div className="toolbar">
          <button
            type="button"
            className="button"
            onClick={() => dispatch({ type: "goto", ply: 0 })}
            aria-label="First position"
          >
            {"⏮"}
          </button>
          <button
            type="button"
            className="button"
            onClick={() => dispatch({ type: "step", delta: -1 })}
            aria-label="Previous move"
          >
            {"◀"}
          </button>
          <button
            type="button"
            className="button"
            onClick={() => dispatch({ type: "step", delta: 1 })}
            aria-label="Next move"
          >
            {"▶"}
          </button>
          <button
            type="button"
            className="button"
            onClick={() => dispatch({ type: "goto", ply: game.moves.length })}
            aria-label="Last position"
          >
            {"⏭"}
          </button>
          <span className="toolbar__spacer" />
          <button
            type="button"
            className="button"
            onClick={() => setOrientation((o) => (o === "white" ? "black" : "white"))}
          >
            Flip board
          </button>
          <button
            type="button"
            className="button"
            onClick={() => {
              dispatch({ type: "reset" });
              setGameTitle(null);
              setNotice(null);
            }}
          >
            Reset
          </button>
          {state && !state.outcome ? (
            <a className="button" href={`#/practice?fen=${encodeURIComponent(state.fen)}`}>
              Practise from here
            </a>
          ) : null}
          <CopyLinkButton
            route={explorerRoute(
              game.startFen,
              game.moves.map((m) => m.uci),
              game.cursor,
            )}
          />
        </div>
        {game.cursor < game.moves.length ? (
          <p className="muted small">Viewing an earlier position. A new move here replaces the later moves.</p>
        ) : null}
      </section>

      <section className="explorer__panel" aria-label="Moves, loading and analysis">
        {notice ? (
          <div className={`notice notice--${notice.kind}`} role={notice.kind === "error" ? "alert" : "status"}>
            <p>{notice.message}</p>
            {notice.problems?.length ? (
              <ul>
                {notice.problems.map((p) => (
                  <li key={p.code}>{p.message}</li>
                ))}
              </ul>
            ) : null}
          </div>
        ) : null}

        <div className="card">
          <h2 className="card__title">Moves</h2>
          <MoveList
            moves={game.moves}
            startFen={game.startFen}
            cursor={game.cursor}
            onSelect={(ply) => dispatch({ type: "goto", ply })}
            marks={marks}
          />
          {Object.keys(marks).length ? <MarkLegend /> : null}
        </div>

        <div className="card">
          <div className="card__head">
            <h2 className="card__title">Game review</h2>
            {review ? (
              <label className="small review__toggle">
                <input type="checkbox" checked={showBest} onChange={(e) => setShowBest(e.target.checked)} /> Show best
                move arrow
              </label>
            ) : null}
          </div>
          <ReviewPanel
            startFen={game.startFen}
            moves={game.moves}
            cursor={game.cursor}
            onSelect={selectPly}
            onReview={setReview}
            title={gameTitle}
          />
        </div>

        <div className="card">
          <h2 className="card__title">Load a position or game</h2>
          <p className="muted small">
            A FEN describes one position. A PGN records a whole game; its main line is loaded so it can be stepped
            through.
          </p>
          <GameLinkLoader
            onLoad={async (pgn, ply) => {
              setPgnText(pgn);
              await importPgn(pgn, ply);
            }}
            onPasteInstead={() => pgnBox.current?.focus()}
          />
          <label className="label" htmlFor="fen-input">
            Position (FEN)
          </label>
          <div className="field-row">
            <input
              id="fen-input"
              className="input mono"
              value={fenInput}
              placeholder="Paste a FEN"
              onChange={(e) => setFenInput(e.target.value)}
            />
            <button
              type="button"
              className="button button--primary"
              disabled={!fenInput.trim()}
              onClick={() => void loadFen()}
            >
              Load
            </button>
          </div>
          <label className="label" htmlFor="pgn-input">
            Game (PGN)
          </label>
          <textarea
            ref={pgnBox}
            id="pgn-input"
            className="input mono textarea"
            rows={5}
            value={pgnText}
            placeholder="Paste a game in PGN"
            onChange={(e) => setPgnText(e.target.value)}
          />
          <div className="field-row">
            <button
              type="button"
              className="button button--primary"
              disabled={!pgnText.trim()}
              onClick={() => void importPgn()}
            >
              Import game
            </button>
            <button type="button" className="button" onClick={() => void exportPgn()}>
              Export current game
            </button>
          </div>
          <ChessComGamePicker
            onLoad={(pgn) => {
              setPgnText(pgn);
              void importPgn(pgn);
            }}
          />
        </div>

        <div className="card">
          <h2 className="card__title">Engine analysis</h2>
          <AnalysisPanel fen={fen} turn={state?.turn ?? "white"} gameOver={Boolean(state?.outcome)} />
        </div>

        <details className="card disclosure">
          <summary className="disclosure__summary">
            <span className="card__title">Position details</span>
            <span className="muted small">
              {board.features
                ? "Material, pawn structure, mobility, the FEN and the position ID"
                : "The FEN and the position ID"}
            </span>
          </summary>
          <div className="field-row disclosure__body">
            <code className="mono fen" aria-label="Current FEN">
              {fen}
            </code>
            <button type="button" className="button" onClick={() => void copyFen()}>
              Copy FEN
            </button>
          </div>
          {board.features ? (
            <FeaturesCard data={features} />
          ) : (
            <>
              <div className="features">
                <dl className="features__summary">
                  <div>
                    <dt>Position ID</dt>
                    <dd className="mono">{state?.position_id || "…"}</dd>
                  </div>
                </dl>
              </div>
              <p className="muted small">
                Material, pawn structure and mobility are measured by the local research lab, which runs the same
                feature code as the experiments.
              </p>
            </>
          )}
        </details>
      </section>
    </div>
  );
}
