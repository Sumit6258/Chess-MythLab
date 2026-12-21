// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The practice game in progress, kept in this browser's localStorage so a
// reload continues it. Nothing leaves the browser. Stored data is checked on
// the way back in; anything unexpected is ignored rather than trusted.

import { MAX_FEN_LENGTH, MAX_PLIES } from "../board/rules";
import { LEVELS } from "./levels";

export const SESSION_KEY = "chess-mythlab-practice";

export interface PracticeSession {
  version: 1;
  startFen: string;
  moves: string[];
  player: "white" | "black";
  level: number;
  /** How the player ended the game early, if they did; the board decides every other ending. */
  ended: "resigned" | "draw" | null;
  /** Set once the finished game is in the learning progress, so it is counted once. */
  recorded?: boolean;
}

const UCI = /^[a-h][1-8][a-h][1-8][qrbn]?$/;

export function validSession(value: unknown): value is PracticeSession {
  if (!value || typeof value !== "object") return false;
  const s = value as Record<string, unknown>;
  return (
    s.version === 1 &&
    typeof s.startFen === "string" &&
    s.startFen.length > 0 &&
    s.startFen.length <= MAX_FEN_LENGTH &&
    Array.isArray(s.moves) &&
    s.moves.length <= MAX_PLIES &&
    s.moves.every((m) => typeof m === "string" && UCI.test(m)) &&
    (s.player === "white" || s.player === "black") &&
    typeof s.level === "number" &&
    LEVELS.some((l) => l.id === s.level) &&
    (s.ended === null || s.ended === "resigned" || s.ended === "draw")
  );
}

export function loadSession(): PracticeSession | null {
  try {
    const raw = window.localStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const value: unknown = JSON.parse(raw);
    return validSession(value) ? value : null;
  } catch {
    return null;
  }
}

export function saveSession(session: PracticeSession): void {
  try {
    window.localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  } catch {
    // Storage blocked or full: the game goes on, it just will not survive a reload.
  }
}

export function clearSession(): void {
  try {
    window.localStorage.removeItem(SESSION_KEY);
  } catch {
    // Nothing to clear.
  }
}
