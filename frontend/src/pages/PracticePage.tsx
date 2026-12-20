// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Custom position practice: set up any position, then play it out against
// Stockfish in the browser. Works the same on the public site and in the
// local lab, and sends nothing anywhere: the game in progress is kept only in
// this browser's storage so a reload continues it.

import { useCallback, useState } from "react";

import type { WorkerFactory } from "../analysis/engine";
import { MAX_FEN_LENGTH, STARTING_FEN } from "../board/rules";
import { PositionEditor, type PracticeSetup } from "../practice/PositionEditor";
import { PracticeGame } from "../practice/PracticeGame";
import { DEFAULT_LEVEL } from "../practice/levels";
import { type PracticeSession, clearSession, loadSession, saveSession } from "../practice/session";

type Mode = { kind: "setup"; fen: string } | { kind: "play"; session: PracticeSession };

interface Props {
  /** A position passed in a link such as #/practice?fen=... */
  initialFen?: string | null;
  workerFactory?: WorkerFactory;
}

export function PracticePage({ initialFen = null, workerFactory }: Props) {
  const [saved, setSaved] = useState<PracticeSession | null>(() => loadSession());
  const [mode, setMode] = useState<Mode>(() => {
    if (initialFen && initialFen.length <= MAX_FEN_LENGTH) return { kind: "setup", fen: initialFen };
    const session = loadSession();
    return session ? { kind: "play", session } : { kind: "setup", fen: STARTING_FEN };
  });

  const change = useCallback((session: PracticeSession) => {
    saveSession(session);
    setSaved(session);
    setMode({ kind: "play", session });
  }, []);

  const start = (setup: PracticeSetup) => {
    // A reload should continue the game, not reopen the editor from a ?fen= link.
    if (window.location.hash.includes("?")) window.history.replaceState(null, "", "#/practice");
    change({ version: 1, startFen: setup.fen, moves: [], player: setup.player, level: setup.level, ended: null });
  };

  return (
    <div className="practice-page">
      <header className="explorer__intro">
        <h1 className="page__title">Practice</h1>
        <p className="muted">
          {mode.kind === "setup"
            ? "Set up any position, an endgame to master or a middlegame to test, and play it out against Stockfish. The engine runs in this browser."
            : "Play the position out against Stockfish. The game is kept in this browser, so a reload continues it."}
        </p>
      </header>
      {mode.kind === "setup" ? (
        <>
          {saved ? (
            <p className="practice__resume small">
              A practice game is in progress.{" "}
              <button type="button" className="link-button" onClick={() => setMode({ kind: "play", session: saved })}>
                Return to it
              </button>{" "}
              or{" "}
              <button
                type="button"
                className="link-button"
                onClick={() => {
                  clearSession();
                  setSaved(null);
                }}
              >
                discard it
              </button>
              .
            </p>
          ) : null}
          <PositionEditor
            key={mode.fen}
            initialFen={mode.fen}
            initialLevel={saved?.level ?? DEFAULT_LEVEL}
            onStart={start}
          />
        </>
      ) : (
        <PracticeGame
          key={`${mode.session.startFen}|${mode.session.player}`}
          session={mode.session}
          onChange={change}
          onEditPosition={(fen) => setMode({ kind: "setup", fen })}
          workerFactory={workerFactory}
        />
      )}
    </div>
  );
}
