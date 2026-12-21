// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// A practice game against Stockfish running in this browser. The board
// service checks every move (the server in the local lab, chess.js on the
// public site); the engine only chooses the reply. Searches are bounded by the
// level's depth and time, and are cancelled whenever the game changes under
// them (take-back, restart, a new level, leaving the page).

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { UciEngine, type WorkerFactory, browserCanRunEngine, browserWorkerFactory } from "../analysis/engine";
import { deviceProfile } from "../analysis/presets";
import { boardService } from "../board/service";
import { recordPractice } from "../learning/store";
import { CopyLinkButton } from "../links/CopyLinkButton";
import { MoveList } from "../chessboard/MoveList";
import { SpecimenBoard } from "../chessboard/SpecimenBoard";
import { positionKey } from "../chessboard/game";
import type { BoardStateResponse, Colour } from "../types/api";
import { canTakeBack, practicePgn, result, reviewLink, takeBack } from "./game";
import { HINT, LEVELS, levelById } from "./levels";
import type { PracticeSession } from "./session";

interface Props {
  session: PracticeSession;
  onChange: (session: PracticeSession) => void;
  onEditPosition: (fen: string) => void;
  workerFactory?: WorkerFactory;
}

interface Notice {
  kind: "error" | "info";
  message: string;
}

const sideName = (side: Colour) => (side === "white" ? "White" : "Black");

export function PracticeGame({ session, onChange, onEditPosition, workerFactory }: Props) {
  const board = boardService();
  const device = useRef(deviceProfile()).current;
  const supported = workerFactory !== undefined || browserCanRunEngine();
  const engineRef = useRef<UciEngine | null>(null);
  const hintAbort = useRef<AbortController | null>(null);

  const [view, setView] = useState<{ key: string; res: BoardStateResponse } | null>(null);
  const [cursor, setCursor] = useState<number | null>(null);
  const [orientation, setOrientation] = useState<Colour>(session.player);
  const [thinking, setThinking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [hint, setHint] = useState<{ from: string; to: string } | null>(null);
  const [hinting, setHinting] = useState(false);
  const [engineError, setEngineError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);
  const [confirmResign, setConfirmResign] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);

  const key = positionKey(session.startFen, session.moves);
  const live = view?.key === key ? view.res : null;
  const state = live?.state ?? null;
  const outcome = result(session, state);
  const playerTurn = state !== null && !outcome && state.turn === session.player;
  const engineTurn = state !== null && !outcome && state.turn !== session.player;

  const engine = useCallback(() => {
    if (!engineRef.current) {
      engineRef.current = new UciEngine(workerFactory ?? browserWorkerFactory(), { hashMb: device.hashMb });
    }
    return engineRef.current;
  }, [workerFactory, device.hashMb]);

  // The engine worker belongs to this page; leaving it stops any search.
  useEffect(
    () => () => {
      hintAbort.current?.abort();
      engineRef.current?.dispose();
      engineRef.current = null;
    },
    [],
  );

  // The authoritative state of the current position, from the board service.
  useEffect(() => {
    setCursor(null);
    setHint(null);
    setHinting(false);
    hintAbort.current?.abort();
    hintAbort.current = null;
    if (view?.key === key) return;
    const controller = new AbortController();
    board
      .boardState(session.startFen, session.moves, controller.signal)
      .then((res) => setView({ key, res }))
      .catch((error: unknown) => {
        if ((error as Error).name !== "AbortError") setNotice({ kind: "error", message: (error as Error).message });
      });
    return () => controller.abort();
    // `key` encodes the start position and every move, so it is the complete dependency.
  }, [key]);

  // The engine replies whenever it is its turn. A change to the game cancels the search.
  useEffect(() => {
    if (!engineTurn || !supported) return;
    const controller = new AbortController();
    const level = levelById(session.level);
    setThinking(true);
    setEngineError(null);
    void (async () => {
      try {
        const uci = engine();
        await uci.setSkillLevel(level.skill);
        const found = await uci.search(
          { startFen: session.startFen, moves: session.moves },
          { depth: level.depth, movetimeMs: level.movetimeMs, multipv: 1 },
          controller.signal,
        );
        if (controller.signal.aborted) return;
        if (!found.bestMove) throw new Error("Stockfish did not return a move.");
        const moves = [...session.moves, found.bestMove];
        const res = await board.boardState(session.startFen, moves, controller.signal);
        if (controller.signal.aborted) return;
        setView({ key: positionKey(session.startFen, moves), res });
        onChange({ ...session, moves });
      } catch (error) {
        if (!controller.signal.aborted && (error as Error).name !== "AbortError") {
          setEngineError((error as Error).message);
        }
      } finally {
        if (!controller.signal.aborted) setThinking(false);
      }
    })();
    return () => {
      controller.abort();
      setThinking(false);
    };
    // The session's moves are encoded in `key`; listing the session object would restart on every render.
  }, [engineTurn, key, session.level, retry, supported]);

  // A finished game goes into the learning progress once. A take-back after
  // that continues the same game without counting it again; Restart starts a new one.
  useEffect(() => {
    if (!outcome || session.recorded) return;
    const playerWon = outcome.score === (session.player === "white" ? "1-0" : "0-1");
    const draw = outcome.score === "1/2-1/2";
    const reason =
      session.ended === "resigned"
        ? "resigned"
        : session.ended === "draw"
          ? "draw claimed"
          : (state?.outcome?.termination ?? "finished").replaceAll("_", " ").toLowerCase();
    recordPractice({
      level: session.level,
      colour: session.player,
      result: draw ? "draw" : playerWon ? "win" : "loss",
      reason: /^[a-z_ ]{1,40}$/.test(reason) ? reason : "finished",
      plies: session.moves.length,
    });
    onChange({ ...session, recorded: true });
  }, [outcome?.score, session.recorded]);

  const playMove = async (uci: string) => {
    if (!playerTurn || cursor !== null) return;
    const moves = [...session.moves, uci];
    setBusy(true);
    try {
      const res = await board.boardState(session.startFen, moves);
      setView({ key: positionKey(session.startFen, moves), res });
      onChange({ ...session, moves });
      setNotice(null);
    } catch (error) {
      setNotice({ kind: "error", message: (error as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const showHint = async () => {
    if (!playerTurn || !supported) return;
    hintAbort.current?.abort();
    const controller = new AbortController();
    hintAbort.current = controller;
    setHinting(true);
    try {
      const uci = engine();
      await uci.setSkillLevel(HINT.skill);
      const found = await uci.search(
        { startFen: session.startFen, moves: session.moves },
        { depth: HINT.depth, movetimeMs: HINT.movetimeMs, multipv: 1 },
        controller.signal,
      );
      if (!controller.signal.aborted && found.bestMove) {
        setHint({ from: found.bestMove.slice(0, 2), to: found.bestMove.slice(2, 4) });
      }
    } catch (error) {
      if (!controller.signal.aborted && (error as Error).name !== "AbortError") {
        setNotice({ kind: "error", message: `The hint could not be found: ${(error as Error).message}` });
      }
    } finally {
      if (hintAbort.current === controller) setHinting(false);
    }
  };

  const download = (text: string) => {
    const url = URL.createObjectURL(new Blob([text], { type: "application/x-chess-pgn" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "chess-mythlab-practice.pgn";
    link.click();
    URL.revokeObjectURL(url);
  };

  const exportGame = async (copy: boolean) => {
    let pgn: string;
    try {
      const res = await board.exportPgn(session.startFen, session.moves);
      pgn = practicePgn(res.pgn, session, outcome?.score ?? null);
    } catch (error) {
      setNotice({ kind: "error", message: (error as Error).message });
      return;
    }
    if (!copy) {
      download(pgn);
      setNotice({ kind: "info", message: "PGN downloaded." });
      return;
    }
    try {
      await navigator.clipboard.writeText(pgn);
      setNotice({ kind: "info", message: "PGN copied to the clipboard." });
    } catch {
      setNotice({ kind: "error", message: "The browser did not allow clipboard access. Use Download PGN instead." });
    }
  };

  const update = (changes: Partial<PracticeSession>) => {
    setConfirmResign(false);
    setNotice(null);
    onChange({ ...session, ...changes });
  };

  // What the board shows: the live position, or an earlier one picked in the move list.
  const shownPly = cursor ?? session.moves.length;
  const shownFen = useMemo(() => {
    if (cursor === null || !live) return state?.fen ?? session.startFen;
    return cursor === 0 ? live.start_fen : (live.moves[cursor - 1]?.fen_after ?? live.start_fen);
  }, [cursor, live, state, session.startFen]);
  const lastUci = shownPly > 0 ? session.moves[shownPly - 1] : undefined;
  const lastMove = lastUci ? { from: lastUci.slice(0, 2), to: lastUci.slice(2, 4) } : null;
  const shownTurn: Colour =
    cursor === null ? (state?.turn ?? "white") : shownFen.split(" ")[1] === "b" ? "black" : "white";

  const status = (() => {
    if (outcome) return `Game over, ${outcome.score}. ${outcome.text}`;
    if (!state) return "Loading the position.";
    if (thinking) return `Stockfish is choosing a move for ${sideName(state.turn)}.`;
    if (engineTurn) return `${sideName(state.turn)} to move (Stockfish).`;
    return `${sideName(state.turn)} to move: the player's turn${state.in_check ? ", in check" : ""}.`;
  })();
  const claimable = playerTurn && (state.can_claim_threefold || state.can_claim_fifty_moves);

  return (
    <div className="practice">
      <section className="practice__board" aria-label="Board">
        <SpecimenBoard
          fen={shownFen}
          turn={shownTurn}
          legalMoves={cursor === null && playerTurn ? state.legal_moves : []}
          lastMove={lastMove}
          checkSquare={cursor === null ? (state?.check_square ?? null) : null}
          arrows={hint && cursor === null ? [hint] : []}
          orientation={orientation}
          disabled={!playerTurn || busy || cursor !== null}
          onMove={(uci) => void playMove(uci)}
        />
        <p className="practice__status" role="status" aria-live="polite">
          {status}
        </p>
        {cursor !== null ? (
          <p className="small muted">
            Viewing an earlier position.{" "}
            <button type="button" className="link-button" onClick={() => setCursor(null)}>
              Back to the game
            </button>
          </p>
        ) : null}
      </section>

      <div className="practice__panel">
        <div className="card">
          <h2 className="card__title">Game</h2>
          <div className="toolbar">
            <button
              type="button"
              className="button"
              disabled={!playerTurn || hinting || !supported || cursor !== null}
              onClick={() => void showHint()}
            >
              {hinting ? "Finding a hint" : "Hint"}
            </button>
            <button
              type="button"
              className="button"
              disabled={!canTakeBack(session) || busy || session.ended !== null}
              onClick={() => update({ moves: takeBack(session) })}
            >
              Take back
            </button>
            <button
              type="button"
              className="button"
              onClick={() => update({ moves: [], ended: null, recorded: false })}
            >
              Restart
            </button>
            {claimable ? (
              <button type="button" className="button" onClick={() => update({ ended: "draw" })}>
                Claim draw
              </button>
            ) : null}
            {confirmResign ? (
              <>
                <button type="button" className="button button--primary" onClick={() => update({ ended: "resigned" })}>
                  Confirm resignation
                </button>
                <button type="button" className="button" onClick={() => setConfirmResign(false)}>
                  Keep playing
                </button>
              </>
            ) : (
              <button
                type="button"
                className="button"
                disabled={outcome !== null || state === null}
                onClick={() => setConfirmResign(true)}
              >
                Resign
              </button>
            )}
          </div>
          {claimable ? (
            <p className="small muted">
              {state.can_claim_threefold
                ? "The position has occurred three times"
                : "Fifty moves have passed without a capture or pawn move"}
              , so a draw can be claimed.
            </p>
          ) : null}
          <label className="label" htmlFor="practice-game-level">
            Engine strength
          </label>
          <select
            id="practice-game-level"
            className="input select"
            value={session.level}
            onChange={(e) => update({ level: Number(e.target.value) })}
          >
            {LEVELS.map((l) => (
              <option key={l.id} value={l.id}>
                {l.label}: {l.description}
              </option>
            ))}
          </select>
          <p className="small muted">
            Playing {sideName(session.player)} against Stockfish 19 in this browser. Levels combine the engine's skill
            setting with a short search; they are not ratings.
          </p>
          {!supported ? (
            <div className="notice notice--error" role="alert">
              <p>This browser cannot run the engine: it needs Web Workers and WebAssembly.</p>
            </div>
          ) : null}
          {engineError ? (
            <div className="notice notice--error" role="alert">
              <p>Stockfish stopped before replying: {engineError}</p>
              <button
                type="button"
                className="button"
                onClick={() => {
                  engineRef.current?.dispose();
                  engineRef.current = null;
                  setRetry((n) => n + 1);
                }}
              >
                Try again
              </button>
            </div>
          ) : null}
        </div>

        <div className="card">
          <h2 className="card__title">Moves</h2>
          <MoveList
            moves={live?.moves ?? []}
            startFen={session.startFen}
            cursor={shownPly}
            onSelect={(ply) => setCursor(ply >= session.moves.length ? null : ply)}
          />
        </div>

        <div className="card">
          <h2 className="card__title">Board and game</h2>
          <div className="toolbar">
            <button
              type="button"
              className="button"
              onClick={() => setOrientation((o) => (o === "white" ? "black" : "white"))}
            >
              Flip board
            </button>
            <button type="button" className="button" onClick={() => onEditPosition(shownFen)}>
              Set up a new position
            </button>
            <CopyLinkButton
              route={`#/practice?fen=${encodeURIComponent(shownFen)}`}
              label="Copy link to this position"
            />
          </div>
          <div className="toolbar">
            <button type="button" className="button" onClick={() => void exportGame(false)}>
              Download PGN
            </button>
            <button type="button" className="button" onClick={() => void exportGame(true)}>
              Copy PGN
            </button>
            <a className="button" href={reviewLink(session)}>
              Review on the analysis board
            </a>
          </div>
          {notice ? (
            <div className={`notice notice--${notice.kind}`} role={notice.kind === "error" ? "alert" : "status"}>
              <p>{notice.message}</p>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
