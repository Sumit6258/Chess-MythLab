// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { routeFromHash } from "../App";
import { MoveList } from "../chessboard/MoveList";
import { PromotionPicker } from "../chessboard/PromotionPicker";
import { STARTING_FEN } from "../chessboard/game";
import { AppShell, COPYRIGHT, FOOTER } from "./AppShell";

afterEach(cleanup);

describe("PromotionPicker", () => {
  it("offers all four pieces and reports the choice", () => {
    const onSelect = vi.fn();
    render(<PromotionPicker colour="white" square="a8" onSelect={onSelect} onCancel={() => {}} />);
    for (const name of ["Queen", "Rook", "Bishop", "Knight"]) {
      expect(screen.getByRole("button", { name })).toBeTruthy();
    }
    fireEvent.click(screen.getByRole("button", { name: "Knight" }));
    expect(onSelect).toHaveBeenCalledWith("n");
  });

  it("can be cancelled", () => {
    const onCancel = vi.fn();
    render(<PromotionPicker colour="black" square="h1" onSelect={() => {}} onCancel={onCancel} />);
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalled();
  });
});

describe("MoveList", () => {
  const moves = [
    { ply: 1, uci: "e2e4", san: "e4", fen_after: "a" },
    { ply: 2, uci: "e7e5", san: "e5", fen_after: "b" },
  ];

  it("marks the current move and navigates on click", () => {
    const onSelect = vi.fn();
    render(<MoveList moves={moves} startFen={STARTING_FEN} cursor={2} onSelect={onSelect} />);
    expect(screen.getByRole("button", { name: "e5" }).getAttribute("aria-current")).toBe("step");
    fireEvent.click(screen.getByRole("button", { name: "e4" }));
    expect(onSelect).toHaveBeenCalledWith(1);
  });

  it("explains how to start when empty", () => {
    render(<MoveList moves={[]} startFen={STARTING_FEN} cursor={0} onSelect={() => {}} />);
    expect(screen.getByText(/No moves yet/)).toBeTruthy();
  });
});

describe("AppShell", () => {
  it("shows the footer attribution and copyright on every page", () => {
    render(
      <AppShell route="about">
        <p>content</p>
      </AppShell>,
    );
    expect(screen.getByText(FOOTER)).toBeTruthy();
    expect(screen.getByText(COPYRIGHT)).toBeTruthy();
    expect(screen.getByRole("link", { name: "About" }).getAttribute("aria-current")).toBe("page");
  });

  it("routes unknown hashes to the explorer", () => {
    expect(routeFromHash("#/system")).toBe("system");
    expect(routeFromHash("#/nowhere")).toBe("explorer");
    expect(routeFromHash("")).toBe("explorer");
  });
});
