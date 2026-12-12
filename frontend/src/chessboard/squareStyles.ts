// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Square highlight styles derived from board state. Pure, so it can be tested without a DOM.

import type { CSSProperties } from "react";

export interface HighlightInput {
  selected: string | null;
  targets: string[];
  occupied: Record<string, string>;
  lastMove: { from: string; to: string } | null;
  checkSquare: string | null;
}

export const HIGHLIGHT = {
  lastMove: "rgba(79, 179, 169, 0.32)",
  selected: "rgba(79, 179, 169, 0.55)",
  target: "rgba(11, 13, 16, 0.38)",
  check: "rgba(224, 100, 92, 0.85)",
} as const;

export function squareStyles(input: HighlightInput): Record<string, CSSProperties> {
  const styles: Record<string, CSSProperties> = {};
  if (input.lastMove) {
    styles[input.lastMove.from] = { backgroundColor: HIGHLIGHT.lastMove };
    styles[input.lastMove.to] = { backgroundColor: HIGHLIGHT.lastMove };
  }
  if (input.checkSquare) {
    styles[input.checkSquare] = {
      ...styles[input.checkSquare],
      background: `radial-gradient(circle, ${HIGHLIGHT.check} 0%, rgba(224,100,92,0.35) 45%, transparent 72%)`,
    };
  }
  if (input.selected) {
    styles[input.selected] = { ...styles[input.selected], backgroundColor: HIGHLIGHT.selected };
  }
  for (const square of input.targets) {
    const capture = square in input.occupied;
    styles[square] = {
      ...styles[square],
      // A dot for quiet moves, a ring for captures, as in most analysis boards.
      backgroundImage: capture
        ? `radial-gradient(circle, transparent 58%, ${HIGHLIGHT.target} 60%)`
        : `radial-gradient(circle, ${HIGHLIGHT.target} 18%, transparent 20%)`,
      cursor: "pointer",
    };
  }
  return styles;
}
