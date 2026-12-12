// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { defaultPieces } from "react-chessboard";

import type { Colour } from "../types/api";

const PIECES: { letter: "q" | "r" | "b" | "n"; name: string; code: string }[] = [
  { letter: "q", name: "Queen", code: "Q" },
  { letter: "r", name: "Rook", code: "R" },
  { letter: "b", name: "Bishop", code: "B" },
  { letter: "n", name: "Knight", code: "N" },
];

interface Props {
  colour: Colour;
  square: string;
  onSelect: (piece: "q" | "r" | "b" | "n") => void;
  onCancel: () => void;
}

/**
 * Choice of promotion piece. All four are always offered, including
 * underpromotion. The artwork is the board's own piece set, so the choice
 * looks exactly like the piece that will appear on the board.
 */
export function PromotionPicker({ colour, square, onSelect, onCancel }: Props) {
  const prefix = colour === "white" ? "w" : "b";
  return (
    <div className="promotion" role="dialog" aria-label={`Promote on ${square}`}>
      <p className="promotion__title">Promote on {square}</p>
      <div className="promotion__choices">
        {PIECES.map((piece) => {
          const render = defaultPieces[`${prefix}${piece.code}`];
          return (
            <button
              key={piece.letter}
              type="button"
              className="promotion__choice"
              aria-label={piece.name}
              title={piece.name}
              onClick={() => onSelect(piece.letter)}
            >
              {render ? render({ svgStyle: { width: "100%", height: "100%" } }) : piece.code}
            </button>
          );
        })}
      </div>
      <button type="button" className="button button--quiet" onClick={onCancel}>
        Cancel
      </button>
    </div>
  );
}
