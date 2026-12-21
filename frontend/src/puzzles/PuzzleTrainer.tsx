// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Solving one puzzle. The board shows the position before the opponent's move,
// plays that move, and then waits for the solver. Every move is checked by the
// board service (the server in the local lab, chess.js on the public site).
// A move is right when it is the stored solution move or, as on Lichess, when
// it gives checkmate. The opponent's replies are played automatically.

import { useCallback, useEffect, useRef, useState } from "react";

import { boardService } from "../board/service";
import { CopyLinkButton } from "../links/CopyLinkButton";
import { SpecimenBoard } from "../chessboard/SpecimenBoard";
import { fenPieces } from "../chessboard/game";
import type { BoardStateResponse, Colour } from "../types/api";
import { type Puzzle, themeLabel } from "./data";

type Phase = "loading" | "setup" | "solving" | "solved" | "shown" | "error";

const PIECE_NAMES: Record<string, string> = { k: "king", q: "queen", r: "rook", b: "bishop", n: "knight", p: "pawn" };

function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true;
}

export function solverColour(fen: string): Colour {
  // The FEN is before the opponent's move, so the solver is the other side.
  return fen.split(" ")[1] === "w" ? "black" : "white";
}

/** The square names and piece the hint points at. */
export function hintFor(fen: string, uci: string): { piece: string; from: string; to: string } {
  const from = uci.slice(0, 2);
  const letter = fenPieces(fen)[from] ?? "";
  return { piece: PIECE_NAMES[letter.toLowerCase()] ?? "piece", from, to: uci.slice(2, 4) };
}

interface Props {
  puzzle: Puzzle;
  /** Called once when the puzzle is solved; ``clean`` means no wrong move, hint or shown solution. */
  onSolved: (id: string, clean: boolean) => void;
  /**
   * Called once per showing, at the first decisive moment: ``true`` for a clean
   * solve, ``false`` at the first wrong move, hint or shown solution. This is
   * what the puzzle rating counts.
   */
  onAttempt?: (ok: boolean) => void;
  onNext: () => void;
  /** Delay before the opponent's moves, in ms (tests pass 0). */
  delayMs?: number;
  /** A Chess MythLab link that opens this puzzle, for sharing. */
  shareRoute?: string;
}

export function PuzzleTrainer({ puzzle, onSolved, onAttempt, onNext, delayMs, shareRoute }: Props) {
  const board = boardService();
  const delay = delayMs ?? (prefersReducedMotion() ? 120 : 550);
  const solver = solverColour(puzzle.fen);
  const [view, setView] = useState<BoardStateResponse | null>(null);
  const [played, setPlayed] = useState(0);
  const [phase, setPhase] = useState<Phase>("loading");
  const [feedback, setFeedback] = useState<{ kind: "right" | "wrong"; text: string } | null>(null);
  const [hint, setHint] = useState(0);
  const [mistakes, setMistakes] = useState(0);
  const [helped, setHelped] = useState(false);
  const [orientation, setOrientation] = useState<Colour>(solver);
  const [error, setError] = useState<string | null>(null);
  const [startFen, setStartFen] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const timers = useRef<number[]>([]);
  const live = useRef(true);
  const reported = useRef(false);
  const decided = useRef(false);
  const decide = (ok: boolean) => {
    if (decided.current) return;
    decided.current = true;
    onAttempt?.(ok);
  };

  const later = useCallback((fn: () => void, ms: number) => {
    timers.current.push(window.setTimeout(fn, ms));
  }, []);

  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
      timers.current.forEach((t) => window.clearTimeout(t));
      timers.current = [];
    };
  }, []);

  const show = useCallback(
    async (count: number, extra: string[] = []): Promise<BoardStateResponse | null> => {
      try {
        const res = await board.boardState(puzzle.fen, [...puzzle.moves.slice(0, count), ...extra]);
        if (!live.current) return null;
        setView(res);
        setPlayed(count);
        return res;
      } catch (err) {
        if (live.current) {
          setError((err as Error).message);
          setPhase("error");
        }
        return null;
      }
    },
    [board, puzzle],
  );

  // Set up: the position before the opponent's move, then the move itself.
  useEffect(() => {
    void (async () => {
      const first = await show(0);
      if (!first) return;
      setPhase("setup");
      later(() => {
        void show(1).then((res) => {
          if (!res) return;
          setStartFen(res.state.fen);
          setPhase("solving");
        });
      }, delay);
    })();
  }, [show, later, delay]);

  const finish = (clean: boolean, text: string) => {
    setPhase("solved");
    setFeedback({ kind: "right", text });
    setHint(0);
    decide(clean);
    if (!reported.current) {
      reported.current = true;
      onSolved(puzzle.id, clean);
    }
  };

  const playMove = async (uci: string) => {
    if (phase !== "solving" || !view || checking) return;
    setChecking(true);
    try {
      await judge(uci);
    } finally {
      if (live.current) setChecking(false);
    }
  };

  const judge = async (uci: string) => {
    const expected = puzzle.moves[played];
    if (uci === expected) {
      const next = played + 1;
      const res = await show(next);
      if (!res) return;
      setHint(0);
      if (next >= puzzle.moves.length) {
        finish(
          mistakes === 0 && !helped,
          mistakes
            ? `Solved, after ${mistakes} wrong ${mistakes === 1 ? "try" : "tries"}.`
            : helped
              ? "Solved, with help."
              : "Solved.",
        );
        return;
      }
      setFeedback({ kind: "right", text: "Right. Keep going." });
      setPhase("setup");
      later(() => {
        void show(next + 1).then((after) => after && setPhase("solving"));
      }, delay);
      return;
    }
    // Any checkmate solves the puzzle, as on Lichess.
    try {
      const res = await board.boardState(puzzle.fen, [...puzzle.moves.slice(0, played), uci]);
      if (!live.current) return;
      if (res.state.outcome?.termination === "checkmate") {
        setView(res);
        finish(mistakes === 0 && !helped, helped || mistakes ? "Checkmate. Solved, with help." : "Checkmate. Solved.");
        return;
      }
    } catch {
      // An illegal move cannot reach here (the board only offers legal ones); treat it as wrong.
    }
    decide(false);
    setMistakes((n) => n + 1);
    setFeedback({ kind: "wrong", text: "Not the move. Try again." });
  };

  const giveHint = () => {
    decide(false);
    setHelped(true);
    setHint((h) => Math.min(h + 1, 2));
  };

  const showSolution = () => {
    decide(false);
    setHelped(true);
    setHint(0);
    setPhase("shown");
    setFeedback(null);
    const remaining = puzzle.moves.length - played;
    for (let i = 1; i <= remaining; i += 1) later(() => void show(played + i), delay * i);
  };

  const retry = () => {
    timers.current.forEach((t) => window.clearTimeout(t));
    timers.current = [];
    setHelped((h) => h || mistakes > 0 || phase === "shown");
    setMistakes(0);
    setHint(0);
    setFeedback(null);
    void show(1).then((res) => res && setPhase("solving"));
  };

  const state = view?.state ?? null;
  const expected = puzzle.moves[played];
  const hinted = hint > 0 && phase === "solving" && state && expected ? hintFor(state.fen, expected) : null;
  const lastUci = view?.moves.at(-1)?.uci ?? null;
  const solverName = solver === "white" ? "White" : "Black";
  const status = (() => {
    if (phase === "error") return `The puzzle could not be shown: ${error ?? "unknown error"}`;
    if (phase === "loading") return "Loading the puzzle.";
    if (phase === "setup") return played === 0 ? "The opponent is about to move." : "The opponent replies.";
    if (phase === "shown") return "The solution, move by move.";
    if (phase === "solved") return feedback?.text ?? "Solved.";
    return `${solverName} to move: find the best move.`;
  })();
  const finished = phase === "solved" || phase === "shown";
  const reviewMoves = view?.moves.map((m) => m.uci).join(",") ?? "";

  return (
    <div className="practice">
      <section className="practice__board" aria-label="Board">
        <SpecimenBoard
          fen={state?.fen ?? puzzle.fen}
          turn={state?.turn ?? "white"}
          legalMoves={phase === "solving" ? (state?.legal_moves ?? []) : []}
          lastMove={lastUci ? { from: lastUci.slice(0, 2), to: lastUci.slice(2, 4) } : null}
          checkSquare={state?.check_square ?? null}
          arrows={hinted && hint >= 2 ? [{ from: hinted.from, to: hinted.to }] : []}
          orientation={orientation}
          disabled={phase !== "solving" || checking}
          onMove={(uci) => void playMove(uci)}
        />
        <p className="practice__status" role="status" aria-live="polite">
          {status}
        </p>
        {feedback && phase === "solving" ? (
          <p className={`puzzle__feedback puzzle__feedback--${feedback.kind}`}>{feedback.text}</p>
        ) : null}
        {hinted ? (
          <p className="small muted">
            Hint: move the {hinted.piece} on {hinted.from}
            {hint >= 2 ? `, to ${hinted.to} (the arrow on the board)` : ""}.
          </p>
        ) : null}
      </section>

      <div className="practice__panel">
        <div className="card">
          <h2 className="card__title">Puzzle</h2>
          <div className="toolbar">
            {finished ? (
              <>
                <button type="button" className="button button--primary" onClick={onNext}>
                  Next puzzle
                </button>
                <button type="button" className="button" onClick={retry}>
                  Try again
                </button>
              </>
            ) : (
              <>
                <button type="button" className="button" disabled={phase !== "solving" || hint >= 2} onClick={giveHint}>
                  {hint === 0 ? "Hint" : "Show the move"}
                </button>
                <button type="button" className="button" disabled={phase !== "solving"} onClick={showSolution}>
                  Show solution
                </button>
                <button type="button" className="button" onClick={onNext}>
                  Skip
                </button>
              </>
            )}
            <button
              type="button"
              className="button"
              onClick={() => setOrientation((o) => (o === "white" ? "black" : "white"))}
            >
              Flip board
            </button>
          </div>
          <dl className="puzzle__facts">
            <dt>Rating</dt>
            <dd>{puzzle.rating}</dd>
            <dt>Solving side</dt>
            <dd>{solverName}</dd>
            <dt>Themes</dt>
            <dd>{puzzle.themes.map(themeLabel).join(", ")}</dd>
          </dl>
          {phase === "error" ? (
            <div className="notice notice--error" role="alert">
              <p>This puzzle could not be shown. Skip to the next one.</p>
            </div>
          ) : null}
        </div>

        {finished ? (
          <div className="card">
            <h2 className="card__title">Look deeper</h2>
            <div className="toolbar">
              <a className="button" href={`#/explorer?fen=${encodeURIComponent(puzzle.fen)}&moves=${reviewMoves}`}>
                Analyse on the board
              </a>
              {startFen ? (
                <a className="button" href={`#/practice?fen=${encodeURIComponent(startFen)}`}>
                  Practise from the puzzle position
                </a>
              ) : null}
            </div>
          </div>
        ) : null}

        <div className="card">
          <h2 className="card__title">Source</h2>
          <p className="small">
            Lichess puzzle{" "}
            <a href={`https://lichess.org/training/${puzzle.id}`} target="_blank" rel="noopener noreferrer">
              {puzzle.id}
            </a>
            {puzzle.game_url ? (
              <>
                , from{" "}
                <a href={puzzle.game_url} target="_blank" rel="noopener noreferrer">
                  this game
                </a>
              </>
            ) : null}
            . Played {puzzle.plays.toLocaleString("en")} times on Lichess.
          </p>
          {shareRoute ? <CopyLinkButton route={shareRoute} label="Copy link to this puzzle" /> : null}
        </div>
      </div>
    </div>
  );
}
