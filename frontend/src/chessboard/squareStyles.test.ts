// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { describe, expect, it } from "vitest";

import { HIGHLIGHT, squareStyles } from "./squareStyles";

describe("squareStyles", () => {
  it("highlights the last move", () => {
    const styles = squareStyles({
      selected: null,
      targets: [],
      occupied: {},
      lastMove: { from: "e2", to: "e4" },
      checkSquare: null,
    });
    expect(styles.e2?.backgroundColor).toBe(HIGHLIGHT.lastMove);
    expect(styles.e4?.backgroundColor).toBe(HIGHLIGHT.lastMove);
  });

  it("uses dots for quiet moves and rings for captures", () => {
    const styles = squareStyles({
      selected: "d4",
      targets: ["d5", "e5"],
      occupied: { d4: "Q", e5: "p" },
      lastMove: null,
      checkSquare: null,
    });
    expect(styles.d4?.backgroundColor).toBe(HIGHLIGHT.selected);
    expect(String(styles.d5?.backgroundImage)).toContain("18%");
    expect(String(styles.e5?.backgroundImage)).toContain("58%");
  });

  it("marks the king in check", () => {
    const styles = squareStyles({ selected: null, targets: [], occupied: {}, lastMove: null, checkSquare: "e1" });
    expect(String(styles.e1?.background)).toContain("radial-gradient");
  });
});
