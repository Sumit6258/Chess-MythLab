// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Game links: which URLs are accepted, fetching one game from Lichess or
// finding it on Chess.com (with a stand-in for fetch), the failures a visitor
// can meet, and Chess MythLab share links.

import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fenFromHash, movesFromHash, plyFromHash, puzzleLinkFromHash } from "../App";
import { ExplorerPage, titleFromPgn } from "../pages/ExplorerPage";
import { findGame } from "../sources/chesscom";
import { CopyLinkButton } from "./CopyLinkButton";
import { GameLinkLoader } from "./GameLinkLoader";
import { GameLinkError, MAX_PGN_CHARS, explorerRoute, fetchLichessPgn, parseGameLink, shareUrl } from "./gameLinks";

const PGN = `[Event "Casual game"]
[Site "https://lichess.org/AbCdEfGh"]
[White "Ann"]
[Black "Bob"]
[Result "1-0"]
[Variant "Standard"]

1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 1-0
`;
const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const answer = (body: string, status = 200) =>
  vi.fn(async () => new Response(body, { status })) as unknown as typeof fetch;
const kindOf = async (promise: Promise<unknown>) => {
  try {
    await promise;
  } catch (error) {
    return (error as { kind?: string }).kind ?? (error as Error).name;
  }
  return "resolved";
};

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

describe("game link parsing", () => {
  it.each([
    ["https://lichess.org/AbCdEfGh", "AbCdEfGh", null],
    ["lichess.org/AbCdEfGh/black", "AbCdEfGh", null],
    ["https://lichess.org/AbCdEfGhIjKl", "AbCdEfGh", null],
    ["https://lichess.org/game/787zsVup/black#48", "787zsVup", 48],
    ["  http://www.lichess.org/AbCdEfGh/white#7  ", "AbCdEfGh", 7],
  ])("reads the Lichess link %s", (text, id, ply) => {
    expect(parseGameLink(text)).toMatchObject({ site: "lichess", id, ply });
  });

  it.each([
    ["https://www.chess.com/game/live/123456789", "live"],
    ["chess.com/game/daily/42?move=3", "daily"],
    ["https://www.chess.com/live/game/123456789", "live"],
    ["https://www.chess.com/daily/game/42", "daily"],
    ["https://www.chess.com/analysis/game/live/123456789?tab=review", "live"],
    ["https://www.chess.com/game/123456789", "live"],
  ])("reads the Chess.com link %s", (text, kind) => {
    expect(parseGameLink(text)).toMatchObject({ site: "chesscom", kind });
  });

  it.each([
    "",
    "not a link",
    "javascript:alert(1)",
    "ftp://lichess.org/AbCdEfGh",
    "https://lichess.org.evil.example/AbCdEfGh",
    "https://evil.example/lichess.org/AbCdEfGh",
    "https://user:pass@lichess.org/AbCdEfGh",
    "https://lichess.org:8443/AbCdEfGh",
    "https://lichess.org/training",
    "https://lichess.org/analysis",
    "https://lichess.org/@/someone",
    "https://lichess.org/AbCdEfGh/../../api",
    "https://www.chess.com/member/someone",
    "https://www.chess.com/game/live/12ab",
    "https://api.chess.com/game/live/123",
    `https://lichess.org/${"a".repeat(400)}`,
  ])("refuses %s", (text) => {
    expect(() => parseGameLink(text)).toThrow(GameLinkError);
  });
});

describe("fetching from Lichess", () => {
  it("asks for exactly one game, without cookies or a referrer", async () => {
    const fetchImpl = answer(PGN);
    expect(await fetchLichessPgn("AbCdEfGh", { fetchImpl })).toBe(PGN);
    const [url, init] = vi.mocked(fetchImpl).mock.calls[0] as [string, RequestInit];
    expect(vi.mocked(fetchImpl)).toHaveBeenCalledTimes(1);
    expect(url).toMatch(/^https:\/\/lichess\.org\/game\/export\/AbCdEfGh\?/);
    expect(init).toMatchObject({ credentials: "omit", referrerPolicy: "no-referrer" });
    // Accept is a CORS-safelisted header; any other would trigger a preflight request.
    expect(Object.keys(init.headers as object)).toEqual(["Accept"]);
  });

  it("explains each failure", async () => {
    const run = (fetchImpl: typeof fetch) => kindOf(fetchLichessPgn("AbCdEfGh", { fetchImpl }));
    expect(await run(answer("", 404))).toBe("not_found");
    expect(await run(answer("", 429))).toBe("rate_limited");
    expect(await run(answer("", 503))).toBe("unavailable");
    expect(await run(answer("<!doctype html>"))).toBe("unavailable");
    expect(await run(answer(`[Event "x"]${"a".repeat(MAX_PGN_CHARS)}`))).toBe("unavailable");
    expect(await run(answer(PGN.replace("Standard", "Chess960")))).toBe("unsupported");
    expect(await run(vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))) as never)).toBe("blocked");
    expect(await kindOf(fetchLichessPgn("../x", { fetchImpl: answer(PGN) }))).toBe("invalid");
  });

  it("times out, also while the body is still arriving, and can be cancelled", async () => {
    const stalled = vi.fn(async (_url: string, init: RequestInit) => ({
      ok: true,
      status: 200,
      text: () =>
        new Promise((_resolve, reject) => {
          const stop = () => reject(new DOMException("aborted", "AbortError"));
          if (init.signal?.aborted) stop();
          else init.signal?.addEventListener("abort", stop);
        }),
    })) as unknown as typeof fetch;
    expect(await kindOf(fetchLichessPgn("AbCdEfGh", { fetchImpl: stalled, timeoutMs: 5 }))).toBe("timeout");
    const controller = new AbortController();
    const pending = kindOf(fetchLichessPgn("AbCdEfGh", { fetchImpl: stalled, signal: controller.signal }));
    controller.abort();
    expect(await pending).toBe("AbortError");
  });
});

describe("finding a Chess.com game", () => {
  const month = (m: string) => `https://api.chess.com/pub/player/ann/games/2026/${m}`;
  const entry = (id: number) => ({
    url: `https://www.chess.com/game/live/${id}`,
    pgn: PGN,
    end_time: 1_760_000_000,
    time_class: "blitz",
    time_control: "300",
    rules: "chess",
    rated: true,
    white: { username: "Ann", rating: 1500, result: "win" },
    black: { username: "Bob", rating: 1490, result: "resigned" },
  });
  const server = (archives: string[], games: Record<string, unknown[]>) => {
    const asked: string[] = [];
    const impl = vi.fn(async (url: string) => {
      asked.push(url);
      const body = url.endsWith("/archives") ? { archives } : { games: games[url] ?? [] };
      return new Response(JSON.stringify(body), { status: 200 });
    }) as unknown as typeof fetch;
    return { asked, impl };
  };

  it("reads the newest month first and stops when the game is found", async () => {
    const { asked, impl } = server([month("08"), month("09"), month("10")], {
      [month("10")]: [entry(1)],
      [month("09")]: [entry(123456789)],
    });
    const found = await findGame("Ann", { kind: "live", id: "123456789" }, { fetchImpl: impl });
    expect(found.url).toContain("123456789");
    expect(asked.slice(1)).toEqual([month("10"), month("09")]);
  });

  it("does not mistake a longer game number for the one asked for", async () => {
    const { impl } = server([month("10")], { [month("10")]: [entry(9123)] });
    expect(await kindOf(findGame("ann", { kind: "live", id: "123" }, { fetchImpl: impl }))).toBe("not_found");
  });

  it("reads at most twelve months, and only this player's archives", async () => {
    const months = Array.from({ length: 30 }, (_, i) => {
      const year = 2024 + Math.floor(i / 12);
      return `https://api.chess.com/pub/player/ann/games/${year}/${String((i % 12) + 1).padStart(2, "0")}`;
    });
    const { asked, impl } = server([...months, "https://evil.example/pub/player/ann/games/2026/12"], {});
    expect(await kindOf(findGame("ann", { kind: "live", id: "5" }, { fetchImpl: impl }))).toBe("not_found");
    expect(asked).toHaveLength(13);
    expect(asked.every((u) => u.startsWith("https://api.chess.com/pub/player/ann/"))).toBe(true);
  });
});

describe("the game link box", () => {
  const input = () => screen.getByLabelText("Game link");
  const openLink = (text: string) => {
    fireEvent.change(input(), { target: { value: text } });
    fireEvent.click(screen.getByRole("button", { name: "Open game" }));
  };

  it("loads a Lichess game at the linked ply", async () => {
    const onLoad = vi.fn();
    render(<GameLinkLoader onLoad={onLoad} onPasteInstead={() => undefined} fetchImpl={answer(PGN)} />);
    openLink("https://lichess.org/AbCdEfGh#3");
    await waitFor(() => expect(onLoad).toHaveBeenCalledWith(PGN, 3));
  });

  it("asks for a username before contacting Chess.com", () => {
    const fetchImpl = answer("{}");
    render(<GameLinkLoader onLoad={() => undefined} onPasteInstead={() => undefined} fetchImpl={fetchImpl} />);
    openLink("https://www.chess.com/game/live/123456789");
    expect(screen.getByLabelText("Username of either player")).toBeTruthy();
    expect(vi.mocked(fetchImpl)).not.toHaveBeenCalled();
  });

  it("makes no request for a bad link, and offers pasting the PGN", () => {
    const fetchImpl = answer(PGN);
    const paste = vi.fn();
    render(<GameLinkLoader onLoad={() => undefined} onPasteInstead={paste} fetchImpl={fetchImpl} />);
    openLink("https://example.org/AbCdEfGh");
    expect(screen.getByRole("alert").textContent).toContain("Paste a game link from Lichess");
    fireEvent.click(screen.getByRole("button", { name: "Paste the PGN instead" }));
    expect(paste).toHaveBeenCalled();
    expect(vi.mocked(fetchImpl)).not.toHaveBeenCalled();
  });
});

describe("share links", () => {
  beforeEach(() => vi.stubEnv("VITE_APP_MODE", "static"));

  it("carry the position, moves and ply, and nothing else", () => {
    const route = explorerRoute(START, ["e2e4", "e7e5", "g1f3"], 2);
    expect(fenFromHash(route)).toBe(START);
    expect(movesFromHash(route)).toEqual(["e2e4", "e7e5", "g1f3"]);
    expect(plyFromHash(route)).toBe(2);
    expect([...new URLSearchParams(route.split("?")[1]).keys()]).toEqual(["fen", "moves", "ply"]);
    // At the end of the game the ply is left out.
    expect(explorerRoute(START, ["e2e4"], 1)).not.toContain("ply=");
    expect(plyFromHash("#/explorer?ply=-1")).toBeNull();
    expect(puzzleLinkFromHash("#/puzzles?band=b3&id=00008")).toEqual({ band: "b3", id: "00008" });
    expect(shareUrl("#/puzzles?band=b3")).toBe(`${window.location.origin}${window.location.pathname}#/puzzles?band=b3`);
  });

  it("open the same game at the same move", async () => {
    render(<ExplorerPage initialFen={START} initialMoves={["e2e4", "e7e5", "g1f3"]} initialPly={2} />);
    await waitFor(() => {
      expect(document.querySelector('[data-square="e5"] [data-piece]')?.getAttribute("data-piece")).toBe("bP");
      expect(document.querySelector('[data-square="g1"] [data-piece]')?.getAttribute("data-piece")).toBe("wN");
    });
    expect(screen.getByText("Nf3")).toBeTruthy();
  });

  it("copies the link, or shows it when the clipboard is blocked", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    const { unmount } = render(<CopyLinkButton route="#/puzzles?band=b1&id=00008" />);
    fireEvent.click(screen.getByRole("button", { name: "Copy link" }));
    await screen.findByRole("button", { name: "Link copied" });
    expect(writeText).toHaveBeenCalledWith(shareUrl("#/puzzles?band=b1&id=00008"));
    unmount();
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText: vi.fn().mockRejectedValue(new Error("no")) } });
    render(<CopyLinkButton route="#/puzzles?band=b1&id=00008" />);
    fireEvent.click(screen.getByRole("button", { name: "Copy link" }));
    const field = (await screen.findByLabelText("Link to copy")) as HTMLInputElement;
    expect(field.value).toContain("#/puzzles?band=b1&id=00008");
  });

  it("names a game from its PGN tags only when both players are given", () => {
    expect(titleFromPgn(PGN)).toBe("Ann vs Bob");
    expect(titleFromPgn('[White "?"]\n[Black "Bob"]')).toBeNull();
  });
});
