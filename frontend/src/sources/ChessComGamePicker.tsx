// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// "Load a game from Chess.com" on the analysis board: a player's recent
// standard games, fetched in this browser only when asked, one of which is
// loaded into the board (and from there into the game review).

import { useRef, useState } from "react";

import { type ChessComGame, ChessComError, endDate, outcome, recentGames } from "./chesscom";

interface Props {
  onLoad: (pgn: string) => void;
}

const player = (side: ChessComGame["white"]) => (side.rating === null ? side.username : `${side.username} (${side.rating})`);

export function ChessComGamePicker({ onLoad }: Props) {
  const [username, setUsername] = useState("");
  const [games, setGames] = useState<ChessComGame[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const controller = useRef<AbortController | null>(null);

  const find = async () => {
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    setBusy(true);
    setError(null);
    setGames(null);
    try {
      const found = await recentGames(username, { signal: current.signal });
      if (current.signal.aborted) return;
      setGames(found);
      if (found.length === 0) setError("No recent standard games were found for this player.");
    } catch (err) {
      if ((err as Error).name === "AbortError") return;
      setError(err instanceof ChessComError ? err.message : "The games could not be loaded.");
    } finally {
      if (controller.current === current) setBusy(false);
    }
  };

  return (
    <details className="chesscom-picker">
      <summary className="chesscom-picker__summary">Load a game from Chess.com</summary>
      <p className="muted small">
        This browser asks the Chess.com Published-Data API (api.chess.com) for the player&apos;s recent games.
        Nothing is sent anywhere else, and nothing is stored.
      </p>
      <div className="field-row">
        <label className="sr-only" htmlFor="chesscom-user">
          Chess.com username
        </label>
        <input
          id="chesscom-user"
          className="input mono chesscom-picker__input"
          value={username}
          placeholder="Chess.com username"
          autoComplete="off"
          spellCheck={false}
          onChange={(e) => setUsername(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && username.trim()) void find();
          }}
        />
        <button type="button" className="button" disabled={busy || !username.trim()} onClick={() => void find()}>
          {busy ? "Looking…" : "Find games"}
        </button>
      </div>
      {error ? (
        <p className="error-text small" role="alert">
          {error}
        </p>
      ) : null}
      {games && games.length > 0 ? (
        <ul className="chesscom-games" aria-label="Recent games">
          {games.map((game) => (
            <li key={game.url || game.pgn.slice(0, 80)}>
              <button type="button" className="chesscom-game" onClick={() => onLoad(game.pgn)}>
                <span className="chesscom-game__players">
                  {player(game.white)} vs {player(game.black)}
                </span>
                <span className="chesscom-game__meta small muted">
                  <span className="mono">{outcome(game)}</span>
                  {game.timeClass ? `, ${game.timeClass}` : ""}
                  {game.rated ? "" : ", casual"}
                  {endDate(game) ? `, ${endDate(game)}` : ""}
                </span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </details>
  );
}
