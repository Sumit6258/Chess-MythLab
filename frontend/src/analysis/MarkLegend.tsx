// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The key to the review marks in the move list.

import { LABELS, SYMBOLS } from "./format";

export function MarkLegend() {
  return (
    <ul className="mark-legend" aria-label="Review marks">
      {(["inaccuracy", "mistake", "blunder"] as const).map((kind) => (
        <li key={kind}>
          <span className={`mark-chip mark-chip--${kind}`} aria-hidden="true">
            {SYMBOLS[kind]}
          </span>
          {LABELS[kind]}
        </li>
      ))}
      <li className="mark-legend__hint">Select a move to see why.</li>
    </ul>
  );
}
