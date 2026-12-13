// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// A small, read-only board for comparing the arms of one unit side by side.

import { Chessboard } from "react-chessboard";

const HIGHLIGHT = { boxShadow: "inset 0 0 0 3px var(--teal-400)" };

export function MiniBoard({
  id,
  fen,
  label,
  caption,
  highlight = [],
}: {
  id: string;
  fen: string;
  label: string;
  caption: string;
  /** Squares whose contents differ from the original position. */
  highlight?: string[];
}) {
  const styles = Object.fromEntries(highlight.map((square) => [square, HIGHLIGHT]));
  return (
    <figure className="arm">
      <figcaption className="arm__label">
        <strong className="mono">{label}</strong>
      </figcaption>
      <div className="arm__board" role="img" aria-label={`${label}: ${caption}. FEN ${fen}`}>
        <Chessboard
          options={{
            id,
            position: fen,
            allowDragging: false,
            showNotation: false,
            animationDurationInMs: 0,
            squareStyles: styles,
            lightSquareStyle: { backgroundColor: "var(--board-light)" },
            darkSquareStyle: { backgroundColor: "var(--board-dark)" },
            boardStyle: { borderRadius: "2px", boxShadow: "0 0 0 1px var(--graphite-600)" },
          }}
        />
      </div>
      <p className="arm__caption small muted">{caption}</p>
    </figure>
  );
}
