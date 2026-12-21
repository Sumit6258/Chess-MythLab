// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Game links: opening a public Lichess or Chess.com game from its URL, and
// building Chess MythLab share links.
//
// Only these game URLs are accepted (anything else is refused before any
// request is made):
//   https://lichess.org/<id>             8-character game ID, or the 12-character
//   https://lichess.org/<id>/white|black player link (its first 8 characters)
//   https://lichess.org/game/<id>...     the form the Lichess databases use
//   ...#<ply>                            optional: open the game at that ply
//   https://www.chess.com/game/live/<n>  also /game/daily/<n>, /live/game/<n>,
//   https://www.chess.com/analysis/game/live/<n>  /daily/game/<n>, /game/<n>
//
// A Lichess game is fetched from lichess.org/game/export/<id>, which allows
// cross-origin requests. Chess.com's public API has no lookup by game ID, so a
// Chess.com game is found in one player's monthly archives (see
// sources/chesscom.ts). Requests carry no cookies or referrer, are cancellable
// and time out; responses are size-capped. Nothing is sent anywhere else.

export type GameLink =
  | { site: "lichess"; id: string; ply: number | null; url: string }
  | { site: "chesscom"; kind: "live" | "daily"; id: string; url: string };

export class GameLinkError extends Error {
  constructor(
    readonly kind: "invalid" | "not_found" | "rate_limited" | "blocked" | "unavailable" | "timeout" | "unsupported",
    message: string,
  ) {
    super(message);
    this.name = "GameLinkError";
  }
}

export const LINK_HELP =
  "Paste a game link from Lichess (lichess.org/AbCdEfGh) or Chess.com (chess.com/game/live/123456789).";
export const PASTE_HELP =
  "Open the game on its site, copy the PGN (Share or Export, then PGN) and paste it into the Game (PGN) box.";

const LICHESS_HOSTS = new Set(["lichess.org", "www.lichess.org"]);
const CHESSCOM_HOSTS = new Set(["chess.com", "www.chess.com"]);
const LICHESS_ID = /^[A-Za-z0-9]{8}(?:[A-Za-z0-9]{4})?$/;
const DIGITS = /^\d{1,15}$/;
// Lichess pages whose path looks like a game ID; these are never games.
const LICHESS_PAGES = new Set([
  "analysis",
  "training",
  "practice",
  "streamer",
  "learning",
  "insights",
  "patreon",
  "calendar",
  "features",
  "settings",
  "password",
  "tutorial",
  "variants",
  "coordinate",
  "community",
  "broadcast",
]);

export const MAX_PGN_CHARS = 512 * 1024;
export const TIMEOUT_MS = 20_000;

function lichess(url: URL): GameLink | null {
  const parts = url.pathname.split("/").filter(Boolean);
  if (parts[0] === "game" || parts[0] === "embed") parts.shift();
  if (parts[0] === "game") parts.shift(); // /embed/game/<id>
  const [id, colour, ...rest] = parts;
  if (!id || !LICHESS_ID.test(id) || LICHESS_PAGES.has(id.toLowerCase()) || rest.length > 0) return null;
  if (colour !== undefined && colour !== "white" && colour !== "black") return null;
  const anchor = /^#(\d{1,4})$/.exec(url.hash);
  const ply = anchor ? Number(anchor[1]) : null;
  const gameId = id.slice(0, 8);
  return { site: "lichess", id: gameId, ply, url: `https://lichess.org/${gameId}` };
}

function chesscom(url: URL): GameLink | null {
  const parts = url.pathname.split("/").filter(Boolean);
  if (parts[0] === "analysis") parts.shift();
  let kind: "live" | "daily" | null = null;
  let id: string | undefined;
  if (parts.length === 3 && parts[0] === "game" && (parts[1] === "live" || parts[1] === "daily")) {
    kind = parts[1];
    id = parts[2];
  } else if (parts.length === 3 && (parts[0] === "live" || parts[0] === "daily") && parts[1] === "game") {
    kind = parts[0];
    id = parts[2];
  } else if (parts.length === 2 && parts[0] === "game") {
    kind = "live";
    id = parts[1];
  }
  if (!kind || !id || !DIGITS.test(id)) return null;
  return { site: "chesscom", kind, id, url: `https://www.chess.com/game/${kind}/${id}` };
}

/** The game a link points to, or an error saying what is accepted. */
export function parseGameLink(text: string): GameLink {
  const trimmed = text.trim();
  if (!trimmed) throw new GameLinkError("invalid", LINK_HELP);
  if (trimmed.length > 300) throw new GameLinkError("invalid", "That link is too long to be a game link.");
  let url: URL;
  try {
    url = new URL(/^[a-z]+:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`);
  } catch {
    throw new GameLinkError("invalid", LINK_HELP);
  }
  if ((url.protocol !== "https:" && url.protocol !== "http:") || url.username || url.password || url.port) {
    throw new GameLinkError("invalid", LINK_HELP);
  }
  const host = url.hostname.toLowerCase();
  const found = LICHESS_HOSTS.has(host) ? lichess(url) : CHESSCOM_HOSTS.has(host) ? chesscom(url) : null;
  if (!found) {
    const site = LICHESS_HOSTS.has(host) || CHESSCOM_HOSTS.has(host) ? "That page is not a game. " : "";
    throw new GameLinkError("invalid", `${site}${LINK_HELP}`);
  }
  return found;
}

type Fetch = typeof fetch;

/** The PGN of a public Lichess game. */
export async function fetchLichessPgn(
  id: string,
  options: { signal?: AbortSignal; fetchImpl?: Fetch; timeoutMs?: number } = {},
): Promise<string> {
  if (!/^[A-Za-z0-9]{8}$/.test(id)) throw new GameLinkError("invalid", LINK_HELP);
  const fetchImpl = options.fetchImpl ?? fetch.bind(globalThis);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), options.timeoutMs ?? TIMEOUT_MS);
  const relay = () => controller.abort();
  options.signal?.addEventListener("abort", relay);
  let status: number;
  let text: string;
  try {
    const response = await fetchImpl(
      `https://lichess.org/game/export/${id}?clocks=false&evals=false&literate=false&opening=true`,
      {
        method: "GET",
        headers: { Accept: "application/x-chess-pgn" },
        credentials: "omit",
        referrerPolicy: "no-referrer",
        mode: "cors",
        signal: controller.signal,
      },
    );
    status = response.status;
    text = response.ok ? await response.text() : "";
  } catch (error) {
    if (options.signal?.aborted) throw error;
    if (controller.signal.aborted) {
      throw new GameLinkError("timeout", `Lichess did not answer in time. ${PASTE_HELP}`);
    }
    // Browsers report a lost connection and an error answer without CORS headers
    // (Lichess documents them only for successful answers) the same way.
    throw new GameLinkError(
      "blocked",
      `The game could not be read from lichess.org. It may not exist, or the connection was blocked. ${PASTE_HELP}`,
    );
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener("abort", relay);
  }
  if (status === 404) throw new GameLinkError("not_found", "Lichess has no public game with that ID.");
  if (status === 429) {
    throw new GameLinkError("rate_limited", "Lichess asked for fewer requests. Try again in a minute.");
  }
  if (status < 200 || status > 299) {
    throw new GameLinkError("unavailable", `Lichess answered ${status}. ${PASTE_HELP}`);
  }
  if (text.length > MAX_PGN_CHARS) throw new GameLinkError("unavailable", "Lichess sent more data than a game needs.");
  if (!/\[Event /.test(text) || /^\s*</.test(text)) {
    throw new GameLinkError("unavailable", `Lichess did not return a PGN. ${PASTE_HELP}`);
  }
  const variant = /\[Variant "([^"]{1,40})"\]/.exec(text)?.[1];
  if (variant && !/^(standard|from position)$/i.test(variant)) {
    throw new GameLinkError("unsupported", `That is a ${variant} game; the analysis board plays standard chess only.`);
  }
  return text;
}

/** An absolute link to a Chess MythLab page, for sharing. Only the hash route and its query are used. */
export function shareUrl(hashRoute: string): string {
  const route = hashRoute.startsWith("#") ? hashRoute : `#${hashRoute}`;
  if (typeof window === "undefined") return route;
  return `${window.location.origin}${window.location.pathname}${route}`;
}

/** The analysis board link for a game: its start position, the moves, and the ply to open at. */
export function explorerRoute(startFen: string, moves: string[], ply?: number | null): string {
  const parts = [`fen=${encodeURIComponent(startFen)}`];
  if (moves.length) parts.push(`moves=${moves.join(",")}`);
  if (ply !== undefined && ply !== null && ply !== moves.length) parts.push(`ply=${ply}`);
  return `#/explorer?${parts.join("&")}`;
}
