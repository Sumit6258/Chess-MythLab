// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ChessComGamePicker } from "./ChessComGamePicker";
import { BLOCKED_HELP, ChessComError, endDate, outcome, parseGames, recentGames, validateUsername } from "./chesscom";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const ARCHIVES = {
  archives: [
    "https://api.chess.com/pub/player/alpha/games/2026/01",
    "https://api.chess.com/pub/player/alpha/games/2026/02",
    "https://evil.example/pub/player/alpha/games/2026/03",
  ],
};

const game = (n: number, over: Record<string, unknown> = {}) => ({
  url: `https://www.chess.com/game/live/${n}`,
  pgn: `[Event "Live Chess"]\n[Result "1-0"]\n\n1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0\n`,
  rules: "chess",
  time_class: "blitz",
  rated: true,
  end_time: 1_767_225_600 + n,
  white: { username: "alpha", rating: 1500, result: "win" },
  black: { username: "beta", rating: 1480, result: "checkmated" },
  ...over,
});

type Routes = Record<string, unknown>;

function fakeFetch(routes: Routes) {
  return vi.fn((url: string, init?: RequestInit) => {
    void init;
    const body = routes[url];
    if (body === undefined) return Promise.resolve(new Response("", { status: 404 }));
    if (body instanceof Response) return Promise.resolve(body);
    if (body instanceof Error) return Promise.reject(body);
    return Promise.resolve(new Response(JSON.stringify(body), { status: 200 }));
  });
}

const ROOT = "https://api.chess.com/pub/player/alpha/games";

describe("recentGames", () => {
  it("reads the newest month and only trusts api.chess.com archive URLs", async () => {
    const many = Array.from({ length: 12 }, (_, i) => game(i));
    const fetchImpl = fakeFetch({ [`${ROOT}/archives`]: ARCHIVES, [`${ROOT}/2026/02`]: { games: many } });
    const games = await recentGames(" Alpha ", { fetchImpl: fetchImpl as unknown as typeof fetch });
    expect(games).toHaveLength(12);
    expect(games[0]?.url).toBe("https://www.chess.com/game/live/11"); // newest first
    expect(fetchImpl.mock.calls.map(([url]) => url)).toEqual([`${ROOT}/archives`, `${ROOT}/2026/02`]);
  });

  it("adds the previous month when the newest is nearly empty, and caps the list", async () => {
    const fetchImpl = fakeFetch({
      [`${ROOT}/archives`]: ARCHIVES,
      [`${ROOT}/2026/02`]: { games: [game(100)] },
      [`${ROOT}/2026/01`]: { games: Array.from({ length: 40 }, (_, i) => game(i)) },
    });
    const games = await recentGames("alpha", { fetchImpl: fetchImpl as unknown as typeof fetch });
    expect(games).toHaveLength(25);
    expect(games[0]?.url).toBe("https://www.chess.com/game/live/100");
    expect(fetchImpl).toHaveBeenCalledTimes(3);
  });

  it("sends plain requests without cookies or a referrer", async () => {
    const fetchImpl = fakeFetch({ [`${ROOT}/archives`]: { archives: [] } });
    await recentGames("alpha", { fetchImpl: fetchImpl as unknown as typeof fetch });
    const init = fetchImpl.mock.calls[0]?.[1];
    expect(init).toMatchObject({ method: "GET", credentials: "omit", referrerPolicy: "no-referrer", mode: "cors" });
    expect(init?.headers).toBeUndefined();
  });

  it("explains a blocked request and how to paste the PGN instead", async () => {
    const fetchImpl = fakeFetch({ [`${ROOT}/archives`]: new TypeError("Failed to fetch") });
    await expect(recentGames("alpha", { fetchImpl: fetchImpl as unknown as typeof fetch })).rejects.toMatchObject({
      kind: "blocked",
      message: BLOCKED_HELP,
    });
  });

  it.each([
    [new Response("", { status: 404 }), "not_found", 'Chess.com has no player "alpha".'],
    [new Response("", { status: 429 }), "rate_limited", "fewer requests"],
    [new Response("", { status: 503 }), "unavailable", "503"],
    [new Response("<html>", { status: 200 }), "unavailable", "unexpected format"],
  ])("reports %#", async (response, kind, message) => {
    const fetchImpl = fakeFetch({ [`${ROOT}/archives`]: response });
    const error = await recentGames("alpha", { fetchImpl: fetchImpl as unknown as typeof fetch }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ChessComError);
    expect((error as ChessComError).kind).toBe(kind);
    expect((error as ChessComError).message).toContain(message);
  });

  it("validates the username before any request", async () => {
    const fetchImpl = fakeFetch({});
    await expect(recentGames("../x", { fetchImpl: fetchImpl as unknown as typeof fetch })).rejects.toMatchObject({ kind: "invalid" });
    expect(fetchImpl).not.toHaveBeenCalled();
    expect(validateUsername("Hikaru_99")).toBe("hikaru_99");
  });
});

describe("parseGames", () => {
  it("keeps standard games with a PGN and reads the sides", () => {
    const games = parseGames({
      games: [game(1), game(2, { rules: "chess960" }), game(3, { pgn: "" }), "junk", game(4, { white: null })],
    });
    expect(games.map((g) => g.url)).toEqual(["https://www.chess.com/game/live/4", "https://www.chess.com/game/live/1"]);
    expect(games[1]?.white).toEqual({ username: "alpha", rating: 1500, result: "win" });
    expect(games[0]?.white).toEqual({ username: "", rating: null, result: "" });
  });

  it("formats results and dates", () => {
    const [win] = parseGames({ games: [game(0)] });
    expect(win && outcome(win)).toBe("1-0");
    const [loss] = parseGames({ games: [game(0, { white: { username: "a", result: "resigned" }, black: { username: "b", result: "win" } })] });
    expect(loss && outcome(loss)).toBe("0-1");
    const [draw] = parseGames({ games: [game(0, { white: { result: "agreed" }, black: { result: "agreed" } })] });
    expect(draw && outcome(draw)).toBe("½-½");
    expect(win && endDate(win)).toBe("2026-01-01");
  });
});

describe("ChessComGamePicker", () => {
  it("makes no request until asked, then loads the chosen game", async () => {
    const fetchMock = fakeFetch({ [`${ROOT}/archives`]: ARCHIVES, [`${ROOT}/2026/02`]: { games: Array.from({ length: 10 }, (_, i) => game(i)) } });
    vi.stubGlobal("fetch", fetchMock);
    const onLoad = vi.fn();
    render(<ChessComGamePicker onLoad={onLoad} />);
    expect(fetchMock).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("Load a game from Chess.com"));
    fireEvent.change(screen.getByLabelText("Chess.com username"), { target: { value: "alpha" } });
    fireEvent.click(screen.getByRole("button", { name: "Find games" }));
    const list = await screen.findByRole("list", { name: "Recent games" });
    expect(list.querySelectorAll("button")).toHaveLength(10);
    const first = screen.getAllByRole("button", { name: /alpha \(1500\) vs beta \(1480\)/ })[0];
    expect(first?.textContent).toContain("1-0, blitz");
    fireEvent.click(first as HTMLElement);
    expect(onLoad).toHaveBeenCalledWith(game(9).pgn);
  });

  it("shows the paste-PGN help when the browser blocks the request", async () => {
    vi.stubGlobal("fetch", fakeFetch({ [`${ROOT}/archives`]: new TypeError("Failed to fetch") }));
    render(<ChessComGamePicker onLoad={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Chess.com username"), { target: { value: "alpha" } });
    fireEvent.click(screen.getByRole("button", { name: "Find games" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("paste it into the Game (PGN) box"));
  });

  it("says so when the player has no recent standard games", async () => {
    vi.stubGlobal("fetch", fakeFetch({ [`${ROOT}/archives`]: { archives: [] } }));
    render(<ChessComGamePicker onLoad={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Chess.com username"), { target: { value: "alpha" } });
    fireEvent.click(screen.getByRole("button", { name: "Find games" }));
    expect((await screen.findByRole("alert")).textContent).toContain("No recent standard games");
  });
});
