// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, api, toErrorDetail } from "./api";

afterEach(() => vi.unstubAllGlobals());

describe("toErrorDetail", () => {
  it("keeps structured errors from the custom handlers", () => {
    const detail = toErrorDetail({ detail: { type: "fen_error", message: "bad", problems: [{ code: "x", message: "y" }] } });
    expect(detail.type).toBe("fen_error");
    expect(detail.problems).toHaveLength(1);
  });

  it("summarises Pydantic validation errors", () => {
    expect(toErrorDetail({ detail: [{ msg: "String should match pattern" }] }).message).toContain("pattern");
  });

  it("handles unexpected bodies", () => {
    expect(toErrorDetail(null).message).toBeTruthy();
  });
});

describe("api client", () => {
  it("sends the full move list for replay", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ moves: [] }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await api.boardState("fen", ["e2e4"]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/board/state");
    expect(JSON.parse(String(init.body))).toEqual({ start_fen: "fen", moves: ["e2e4"] });
  });

  it("raises ApiError with the server detail", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: { type: "move_error", message: "illegal", index: 1 } }), { status: 422 }),
      ),
    );
    await expect(api.boardState("fen", ["e2e4", "e2e4"])).rejects.toMatchObject({
      status: 422,
      detail: { type: "move_error", index: 1 },
    });
  });

  it("explains how to start the API when it is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const error = await api.about().catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).message).toContain("mythlab serve");
  });
});
