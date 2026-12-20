// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Upload } from "../types/api";
import { ChessComImport, type ImportForm, buildImport, monthSpan } from "./ChessComImport";
import { jobLabel } from "./JobStrip";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const LIMITS = { maxMonths: 24, maxGames: 20000 };
const FORM: ImportForm = {
  username: "Alpha",
  first: "2026-01",
  last: "2026-03",
  classes: [],
  ratedOnly: false,
  maxGames: "2000",
  buildDataset: true,
  datasetName: "Chess.com alpha",
  perGame: "4",
};

const INFO = {
  source_name: "Chess.com Published-Data API",
  contact_configured: true,
  max_months: 24,
  max_games: 20000,
  time_classes: ["bullet", "blitz", "rapid", "daily"],
  redistribution: "not cleared",
};

const IMPORTED: Upload = {
  id: "upl_1",
  filename: "chesscom-alpha-2026-01_2026-03.pgn",
  size_bytes: 1000,
  sha256: "x",
  status: "available",
  created_at: "2026-12-19T10:00:00+00:00",
  source: {
    kind: "chesscom",
    source_name: "Chess.com Published-Data API",
    source_url: null,
    licence: "not-cleared",
    redistribution: "not cleared",
    username: "alpha",
    months: ["2026-03", "2026-02", "2026-01"],
    games: 7,
    retrieved_at: "2026-12-19",
  },
};

type Handler = (url: string, init?: RequestInit) => unknown;

function stubApi(handler: Handler, info: unknown = INFO, uploads: Upload[] = []) {
  const fetchMock = vi.fn((url: string, init?: RequestInit) => {
    const custom = handler(url, init);
    const body =
      custom !== undefined
        ? custom
        : url === "/api/sources/chesscom"
          ? info
          : url.startsWith("/api/uploads")
            ? uploads
            : {};
    if (body instanceof Response) return Promise.resolve(body);
    return Promise.resolve(new Response(JSON.stringify(body), { status: 200 }));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

const props = () => ({ onQueued: vi.fn(), refreshKey: "", onBuildDataset: vi.fn(() => Promise.resolve()) });

describe("buildImport", () => {
  it("builds the request body", () => {
    const built = buildImport({ ...FORM, classes: ["blitz"], ratedOnly: true }, LIMITS);
    expect(built).toEqual({
      body: {
        username: "Alpha",
        first_month: "2026-01",
        last_month: "2026-03",
        time_classes: ["blitz"],
        rated_only: true,
        max_games: 2000,
        dataset: { name: "Chess.com alpha", max_per_game: 4 },
      },
    });
  });

  it("sends no time classes when none are ticked and no dataset when unticked", () => {
    const built = buildImport({ ...FORM, buildDataset: false }, LIMITS);
    expect("body" in built && built.body.time_classes).toBe(null);
    expect("body" in built && built.body.dataset).toBe(null);
  });

  it.each([
    [{ username: "ab" }, "3 to 25"],
    [{ username: "../etc" }, "3 to 25"],
    [{ first: "" }, "Find the player's months"],
    [{ first: "2026-04" }, "must come before"],
    [{ first: "2023-01" }, "at most 24 months"],
    [{ maxGames: "0" }, "Max games"],
    [{ maxGames: "1.5" }, "Max games"],
    [{ datasetName: " " }, "name"],
    [{ perGame: "99" }, "Positions per game"],
  ])("rejects %o", (change, message) => {
    const built = buildImport({ ...FORM, ...change }, LIMITS);
    expect("error" in built && built.error).toContain(message);
  });

  it("counts months across a year boundary", () => {
    expect(monthSpan("2025-11", "2026-02")).toBe(4);
    expect(monthSpan("2026-03", "2026-03")).toBe(1);
  });
});

describe("ChessComImport", () => {
  it("finds months, defaults to the newest three and queues an import", async () => {
    let posted: unknown = null;
    const fetchMock = stubApi((url, init) => {
      if (url.startsWith("/api/sources/chesscom/archives")) {
        return { username: "alpha", months: ["2026-03", "2026-02", "2026-01", "2025-12"] };
      }
      if (url === "/api/sources/chesscom/imports") {
        posted = JSON.parse(String(init?.body));
        return { job_id: "job_9" };
      }
      return undefined;
    });
    const p = props();
    render(<ChessComImport {...p} />);
    fireEvent.change(screen.getByLabelText("Chess.com username"), { target: { value: "Alpha" } });
    fireEvent.click(screen.getByRole("button", { name: "Find months" }));
    expect(((await screen.findByLabelText("From")) as HTMLSelectElement).value).toBe("2026-01");
    expect((screen.getByLabelText("To") as HTMLSelectElement).value).toBe("2026-03");
    expect((screen.getByLabelText("Dataset name") as HTMLInputElement).value).toBe("Chess.com alpha");
    expect(fetchMock.mock.calls.some(([url]) => url === "/api/sources/chesscom/archives?username=Alpha")).toBe(true);

    fireEvent.click(screen.getByLabelText("Blitz"));
    fireEvent.click(screen.getByRole("button", { name: "Import games" }));
    await waitFor(() => expect(p.onQueued).toHaveBeenCalledWith("job_9"));
    expect(posted).toMatchObject({
      username: "alpha",
      first_month: "2026-01",
      last_month: "2026-03",
      time_classes: ["blitz"],
      dataset: { name: "Chess.com alpha", max_per_game: 4 },
    });
    expect(screen.getByRole("status").textContent).toContain("Import queued");
  });

  it("makes no request to Chess.com until asked", async () => {
    const fetchMock = stubApi(() => undefined);
    render(<ChessComImport {...props()} />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(fetchMock.mock.calls.every(([url]) => !String(url).includes("archives"))).toBe(true);
    expect(screen.queryByRole("button", { name: "Import games" })).toBeNull();
  });

  it("checks the username before asking the lab", async () => {
    const fetchMock = stubApi(() => undefined);
    render(<ChessComImport {...props()} />);
    fireEvent.change(screen.getByLabelText("Chess.com username"), { target: { value: "a b" } });
    fireEvent.click(screen.getByRole("button", { name: "Find months" }));
    expect((await screen.findByRole("alert")).textContent).toContain("3 to 25");
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes("archives"))).toBe(false);
  });

  it("shows the lab's message when a player is not found", async () => {
    stubApi((url) =>
      url.includes("archives")
        ? new Response(
            JSON.stringify({ detail: { type: "chesscom_not_found", message: "Chess.com has no player 'nobody'." } }),
            { status: 404 },
          )
        : undefined,
    );
    render(<ChessComImport {...props()} />);
    fireEvent.change(screen.getByLabelText("Chess.com username"), { target: { value: "nobody" } });
    fireEvent.click(screen.getByRole("button", { name: "Find months" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Chess.com has no player 'nobody'.");
  });

  it("asks for a contact address when none is configured", async () => {
    stubApi(() => undefined, { ...INFO, contact_configured: false });
    render(<ChessComImport {...props()} />);
    expect(await screen.findByText("CHESSMYTHLAB_CHESSCOM_CONTACT")).toBeTruthy();
  });

  it("lists imported files and builds a dataset from one", async () => {
    stubApi(() => undefined, INFO, [IMPORTED, { ...IMPORTED, id: "upl_2", source: undefined }]);
    const p = props();
    render(<ChessComImport {...p} />);
    expect(await screen.findByText(/2026-01 to 2026-03, 7 games/)).toBeTruthy();
    expect(screen.getByText(", fetched 2026-12-19")).toBeTruthy();
    expect(screen.getAllByRole("button", { name: "Build dataset" })).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Build dataset" }));
    await waitFor(() =>
      expect(p.onBuildDataset).toHaveBeenCalledWith("Chess.com alpha", {
        kind: "pgn",
        upload_id: "upl_1",
        max_games: 7,
        skip_opening_plies: 10,
        max_per_game: 4,
        min_gap_plies: 4,
        seed: 0,
      }),
    );
  });
});

describe("jobLabel", () => {
  it("names a Chess.com import by its player", () => {
    const job = { type: "chesscom_import", payload: { username: "alpha" } } as never;
    expect(jobLabel(job)).toBe("Chess.com import: alpha");
  });
});
