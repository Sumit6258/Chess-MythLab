// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// "Open a game link" on the analysis board. A Lichess link is fetched from
// lichess.org; a Chess.com link needs one player's username, because the
// Chess.com public API finds games only through a player's monthly archives.
// Requests happen only when asked, from this browser, without cookies. Any
// failure says why and offers the manual route: paste the PGN.

import { useRef, useState } from "react";

import { ChessComError, MAX_SEARCH_MONTHS, findGame } from "../sources/chesscom";
import { type GameLink, GameLinkError, fetchLichessPgn, parseGameLink } from "./gameLinks";

interface Props {
  /** Load a fetched game; ``ply`` is where the link pointed, if anywhere. */
  onLoad: (pgn: string, ply: number | null) => Promise<void> | void;
  /** Move focus to the PGN box, for pasting by hand. */
  onPasteInstead: () => void;
}

type Fetch = typeof fetch;

export function GameLinkLoader({ onLoad, onPasteInstead, fetchImpl }: Props & { fetchImpl?: Fetch }) {
  const [text, setText] = useState("");
  const [username, setUsername] = useState("");
  const [link, setLink] = useState<GameLink | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const controller = useRef<AbortController | null>(null);

  const cancel = () => {
    controller.current?.abort();
    controller.current = null;
    setBusy(null);
  };

  const run = async (target: GameLink) => {
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    setError(null);
    try {
      if (target.site === "lichess") {
        setBusy("Fetching the game from lichess.org");
        const pgn = await fetchLichessPgn(target.id, { signal: current.signal, fetchImpl });
        if (current.signal.aborted) return;
        await onLoad(pgn, target.ply);
      } else {
        setBusy("Looking up the player on Chess.com");
        const game = await findGame(username, target, {
          signal: current.signal,
          fetchImpl,
          onMonth: (month, index, total) => setBusy(`Searching ${month} (${index} of ${total} months)`),
        });
        if (current.signal.aborted) return;
        await onLoad(game.pgn, null);
      }
      setText("");
      setLink(null);
    } catch (err) {
      if ((err as Error).name === "AbortError" || current.signal.aborted) return;
      setError(
        err instanceof GameLinkError || err instanceof ChessComError ? err.message : "The game could not be opened.",
      );
    } finally {
      if (controller.current === current) {
        controller.current = null;
        setBusy(null);
      }
    }
  };

  const open = () => {
    setError(null);
    let parsed: GameLink;
    try {
      parsed = parseGameLink(text);
    } catch (err) {
      setLink(null);
      setError(err instanceof GameLinkError ? err.message : "That link could not be read.");
      return;
    }
    setLink(parsed);
    if (parsed.site === "lichess") void run(parsed);
    else if (username.trim()) void run(parsed);
  };

  const needsUser = link?.site === "chesscom";

  return (
    <div className="game-link">
      <label className="label" htmlFor="game-link-input">
        Game link
      </label>
      <div className="field-row">
        <input
          id="game-link-input"
          className="input mono"
          value={text}
          placeholder="lichess.org/… or chess.com/game/live/…"
          autoComplete="off"
          spellCheck={false}
          inputMode="url"
          onChange={(e) => {
            setText(e.target.value);
            setLink(null);
            setError(null);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && text.trim()) open();
          }}
        />
        {busy ? (
          <button type="button" className="button" onClick={cancel}>
            Cancel
          </button>
        ) : (
          <button type="button" className="button button--primary" disabled={!text.trim()} onClick={open}>
            Open game
          </button>
        )}
      </div>
      {needsUser ? (
        <div className="game-link__user">
          <label className="label" htmlFor="game-link-user">
            Username of either player
          </label>
          <p className="muted small">
            Chess.com links do not say who played, and its public API finds games only through a player&apos;s monthly
            archives. The last {MAX_SEARCH_MONTHS} months are searched, newest first.
          </p>
          <div className="field-row">
            <input
              id="game-link-user"
              className="input mono"
              value={username}
              placeholder="Chess.com username"
              autoComplete="off"
              spellCheck={false}
              onChange={(e) => setUsername(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && username.trim() && link && !busy) void run(link);
              }}
            />
            <button
              type="button"
              className="button"
              disabled={!username.trim() || Boolean(busy)}
              onClick={() => link && void run(link)}
            >
              Find the game
            </button>
          </div>
        </div>
      ) : null}
      {busy ? (
        <p className="small muted" role="status">
          {busy}.
        </p>
      ) : null}
      {error ? (
        <div className="game-link__error" role="alert">
          <p className="error-text small">{error}</p>
          <button type="button" className="link-button small" onClick={onPasteInstead}>
            Paste the PGN instead
          </button>
        </div>
      ) : null}
      <p className="muted small">
        The game is fetched by this browser from the site the link points to (lichess.org or api.chess.com), without
        cookies. A game can also be copied as PGN on its site and pasted into the Game (PGN) box.
      </p>
    </div>
  );
}
