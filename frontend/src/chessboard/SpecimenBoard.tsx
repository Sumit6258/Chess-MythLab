// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The Specimen Board: the board that shows the position currently under study.
// It never decides legality itself; it only offers moves the server listed as legal.

import { useMemo, useState } from "react";
import { Chessboard, type PieceDropHandlerArgs, type SquareHandlerArgs, defaultArrowOptions } from "react-chessboard";

import type { Colour, LegalMove } from "../types/api";
import { candidateMoves, fenPieces, movesFrom } from "./game";
import { PromotionPicker } from "./PromotionPicker";
import { squareStyles } from "./squareStyles";

/** Colour of the engine's best-move arrow; named in the text under the board. */
export const BEST_MOVE_ARROW = "#1d4ba3";

interface Props {
  fen: string;
  turn: Colour;
  legalMoves: LegalMove[];
  lastMove: { from: string; to: string } | null;
  checkSquare: string | null;
  orientation: Colour;
  disabled?: boolean;
  /** Arrows to draw, such as the engine's best move. */
  arrows?: { from: string; to: string }[];
  onMove: (uci: string) => void;
}

function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true;
}

export function SpecimenBoard({
  fen,
  turn,
  legalMoves,
  lastMove,
  checkSquare,
  orientation,
  disabled = false,
  arrows = [],
  onMove,
}: Props) {
  const [selected, setSelected] = useState<string | null>(null);
  const [pending, setPending] = useState<{ from: string; to: string } | null>(null);
  const occupied = useMemo(() => fenPieces(fen), [fen]);

  // Clear any selection when the position changes (React's "reset state on
  // prop change" pattern: compare with the previous value during render).
  const [shownFen, setShownFen] = useState(fen);
  if (shownFen !== fen) {
    setShownFen(fen);
    setSelected(null);
    setPending(null);
  }

  const ownPiece = (square: string) => {
    const piece = occupied[square];
    if (!piece) return false;
    return turn === "white" ? piece === piece.toUpperCase() : piece === piece.toLowerCase();
  };

  const attempt = (from: string, to: string): boolean => {
    const candidates = candidateMoves(legalMoves, from, to);
    if (candidates.length === 0) return false;
    if (candidates.some((m) => m.promotion !== null)) {
      setPending({ from, to });
      return false; // the piece returns until a promotion piece is chosen
    }
    const [move] = candidates;
    if (!move) return false;
    setSelected(null);
    onMove(move.uci);
    return true;
  };

  const onSquareClick = ({ square }: SquareHandlerArgs) => {
    if (disabled) return;
    if (selected && candidateMoves(legalMoves, selected, square).length > 0) {
      attempt(selected, square);
      return;
    }
    if (ownPiece(square) && movesFrom(legalMoves, square).length > 0) {
      setSelected(square === selected ? null : square);
    } else {
      setSelected(null);
    }
  };

  const onPieceDrop = ({ sourceSquare, targetSquare }: PieceDropHandlerArgs): boolean => {
    if (disabled || !targetSquare) return false;
    return attempt(sourceSquare, targetSquare);
  };

  const targets = selected ? movesFrom(legalMoves, selected).map((m) => m.to_square) : [];

  return (
    <div className="specimen">
      <Chessboard
        options={{
          id: "specimen",
          position: fen,
          boardOrientation: orientation,
          allowDragging: !disabled,
          canDragPiece: ({ piece }) => !disabled && piece.pieceType.startsWith(turn === "white" ? "w" : "b"),
          onPieceDrop,
          onSquareClick,
          animationDurationInMs: prefersReducedMotion() ? 0 : 120,
          squareStyles: squareStyles({ selected, targets, occupied, lastMove, checkSquare }),
          arrows: arrows.map((a) => ({ startSquare: a.from, endSquare: a.to, color: BEST_MOVE_ARROW })),
          // Deep blue reads on both square colours (about 4:1 on light squares); teal faded into the dark ones.
          arrowOptions: { ...defaultArrowOptions, arrowWidthDenominator: 4, opacity: 0.9, arrowStartOffset: 0.25 },
          allowDrawingArrows: false,
          lightSquareStyle: { backgroundColor: "var(--board-light)" },
          darkSquareStyle: { backgroundColor: "var(--board-dark)" },
          lightSquareNotationStyle: { color: "var(--board-dark)", fontWeight: 600 },
          darkSquareNotationStyle: { color: "var(--board-light)", fontWeight: 600 },
          boardStyle: { borderRadius: "2px", boxShadow: "0 0 0 1px var(--graphite-600)" },
        }}
      />
      {pending ? (
        <PromotionPicker
          colour={turn}
          square={pending.to}
          onCancel={() => setPending(null)}
          onSelect={(piece) => {
            const move = candidateMoves(legalMoves, pending.from, pending.to).find(
              (m) => m.promotion === piece,
            );
            setPending(null);
            setSelected(null);
            if (move) onMove(move.uci);
          }}
        />
      ) : null}
    </div>
  );
}
