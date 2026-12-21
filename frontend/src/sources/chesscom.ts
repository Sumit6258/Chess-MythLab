// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Browser access to one player's recent games through the Chess.com
// Published-Data API, for loading a game into the analysis board.
//
// * Requests happen only when a visitor asks, one at a time, and only to
//   https://api.chess.com/pub/player/... (the CSP's connect-src allows
//   that origin and nothing else outside the site).
// * Plain GETs with no custom headers, no cookies and no referrer, so the
//   browser sends nothing beyond the request itself.
// * Whether Chess.com allows cross-origin reads from browsers is decided by
//   Chess.com. If a request is blocked, the error says how to paste the game's
//   PGN instead.
// * Games are only shown and loaded into the board in this browser; nothing
//   is stored or sent anywhere else.

export const API_ROOT = "https://api.chess.com/pub/player/";
const USERNAME = /^[A-Za-z0-9_-]{3,25}$/;
const ARCHIVE_URL = /^https:\/\/api\.chess\.com\/pub\/player\/[A-Za-z0-9_-]+\/games\/\d{4}\/\d{2}$/;
/** Fetch the month before the newest one too when the newest has fewer games than this. */
const ENOUGH_GAMES = 10;
export const MAX_LISTED = 25;
const MAX_RESPONSE_CHARS = 32 * 1024 * 1024;

export type ChessComErrorKind = "invalid" | "not_found" | "rate_limited" | "blocked" | "unavailable";

export class ChessComError extends Error {
  constructor(
    readonly kind: ChessComErrorKind,
    message: string,
  ) {
    super(message);
    this.name = "ChessComError";
  }
}

export const BLOCKED_HELP =
  "The browser could not read Chess.com's answer. Chess.com may not allow this kind of request from other " +
  "websites, or the connection failed. To review a game anyway, open it on Chess.com, use Share to copy its " +
  "PGN, and paste it into the Game (PGN) box.";

export interface PlayerSide {
  username: string;
  rating: number | null;
  result: string;
}

export interface ChessComGame {
  url: string;
  pgn: string;
  white: PlayerSide;
  black: PlayerSide;
  timeClass: string;
  rated: boolean;
  endTime: number | null;
}

export function validateUsername(username: string): string {
  const name = username.trim();
  if (!USERNAME.test(name)) {
    throw new ChessComError("invalid", "A Chess.com username has 3 to 25 letters, digits, _ or -.");
  }
  return name.toLowerCase();
}

type Fetch = typeof fetch;

async function getJson(url: string, what: string, fetchImpl: Fetch, signal?: AbortSignal): Promise<unknown> {
  if (!url.startsWith(API_ROOT)) throw new ChessComError("invalid", "Only the Chess.com Published-Data API is used.");
  let response: Response;
  try {
    response = await fetchImpl(url, {
      method: "GET",
      credentials: "omit",
      referrerPolicy: "no-referrer",
      mode: "cors",
      signal,
    });
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    throw new ChessComError("blocked", BLOCKED_HELP);
  }
  if (response.status === 404 || response.status === 410) {
    throw new ChessComError("not_found", `Chess.com has no ${what}.`);
  }
  if (response.status === 429) {
    throw new ChessComError("rate_limited", "Chess.com asked for fewer requests. Try again in a minute.");
  }
  if (!response.ok) throw new ChessComError("unavailable", `Chess.com answered ${response.status} for the ${what}.`);
  const text = await response.text();
  if (text.length > MAX_RESPONSE_CHARS) {
    throw new ChessComError("unavailable", `Chess.com sent more data than expected for the ${what}.`);
  }
  try {
    return JSON.parse(text) as unknown;
  } catch {
    throw new ChessComError("unavailable", `Chess.com returned the ${what} in an unexpected format.`);
  }
}

const str = (value: unknown): string => (typeof value === "string" ? value : "");

function side(value: unknown): PlayerSide {
  const record = (value && typeof value === "object" ? value : {}) as Record<string, unknown>;
  return {
    username: str(record.username),
    rating: typeof record.rating === "number" ? record.rating : null,
    result: str(record.result),
  };
}

/** Standard-chess games with a PGN, newest first. Anything else in the answer is ignored. */
export function parseGames(data: unknown): ChessComGame[] {
  const games = (data as { games?: unknown })?.games;
  if (!Array.isArray(games)) throw new ChessComError("unavailable", "Chess.com returned games in an unexpected format.");
  const out: ChessComGame[] = [];
  for (const raw of games) {
    if (!raw || typeof raw !== "object") continue;
    const game = raw as Record<string, unknown>;
    const pgn = str(game.pgn);
    if (game.rules !== "chess" || !pgn.trim()) continue;
    out.push({
      url: str(game.url),
      pgn,
      white: side(game.white),
      black: side(game.black),
      timeClass: str(game.time_class),
      rated: game.rated === true,
      endTime: typeof game.end_time === "number" ? game.end_time : null,
    });
  }
  return out.sort((a, b) => (b.endTime ?? 0) - (a.endTime ?? 0));
}

/**
 * The player's most recent standard games: the newest monthly archive, plus the
 * month before when the newest is nearly empty. At most three requests, in sequence.
 */
export async function recentGames(
  username: string,
  options: { signal?: AbortSignal; fetchImpl?: Fetch } = {},
): Promise<ChessComGame[]> {
  const name = validateUsername(username);
  const fetchImpl = options.fetchImpl ?? fetch.bind(globalThis);
  const archives = await getJson(`${API_ROOT}${name}/games/archives`, `player "${username.trim()}"`, fetchImpl, options.signal);
  const list = (archives as { archives?: unknown })?.archives;
  if (!Array.isArray(list)) throw new ChessComError("unavailable", "Chess.com returned the archive list in an unexpected format.");
  const months = list.filter((u): u is string => typeof u === "string" && ARCHIVE_URL.test(u)).sort().reverse();
  const games: ChessComGame[] = [];
  for (const month of months.slice(0, 2)) {
    games.push(...parseGames(await getJson(month, "games of that month", fetchImpl, options.signal)));
    if (games.length >= ENOUGH_GAMES) break;
  }
  return games.slice(0, MAX_LISTED);
}

/** How many monthly archives a game-link search reads at most, newest first. */
export const MAX_SEARCH_MONTHS = 12;

/**
 * Find one game from a Chess.com game link. The public API has no lookup by
 * game ID, so the player's monthly archives are read newest first until the
 * game appears: at most ``maxMonths`` requests, one at a time, cancellable.
 */
export async function findGame(
  username: string,
  link: { kind: "live" | "daily"; id: string },
  options: {
    signal?: AbortSignal;
    fetchImpl?: Fetch;
    maxMonths?: number;
    onMonth?: (month: string, index: number, total: number) => void;
  } = {},
): Promise<ChessComGame> {
  const name = validateUsername(username);
  if (!/^\d{1,15}$/.test(link.id)) throw new ChessComError("invalid", "That is not a Chess.com game number.");
  const fetchImpl = options.fetchImpl ?? fetch.bind(globalThis);
  const archives = await getJson(`${API_ROOT}${name}/games/archives`, `player "${username.trim()}"`, fetchImpl, options.signal);
  const list = (archives as { archives?: unknown })?.archives;
  if (!Array.isArray(list)) throw new ChessComError("unavailable", "Chess.com returned the archive list in an unexpected format.");
  const months = list
    .filter((u): u is string => typeof u === "string" && ARCHIVE_URL.test(u) && u.toLowerCase().startsWith(`${API_ROOT}${name}/`))
    .sort()
    .reverse()
    .slice(0, Math.max(1, Math.min(options.maxMonths ?? MAX_SEARCH_MONTHS, MAX_SEARCH_MONTHS)));
  const wanted = `/game/${link.kind}/${link.id}`;
  for (const [index, month] of months.entries()) {
    options.onMonth?.(month.slice(-7).replace("/", "-"), index + 1, months.length);
    const games = parseGames(await getJson(month, "games of that month", fetchImpl, options.signal));
    const found = games.find((g) => g.url.endsWith(wanted) || g.url.endsWith(`/game/${link.id}`));
    if (found) return found;
  }
  throw new ChessComError(
    "not_found",
    months.length
      ? `That game is not among ${username.trim()}'s standard games of the last ${months.length} month${months.length === 1 ? "" : "s"}. Check the username, or paste the PGN.`
      : `${username.trim()} has no games on Chess.com.`,
  );
}

/** The result as written in a PGN, for example 1-0 or ½-½. */
export function outcome(game: ChessComGame): string {
  if (game.white.result === "win") return "1-0";
  if (game.black.result === "win") return "0-1";
  return "½-½";
}

export function endDate(game: ChessComGame): string {
  if (game.endTime === null) return "";
  return new Date(game.endTime * 1000).toISOString().slice(0, 10);
}
