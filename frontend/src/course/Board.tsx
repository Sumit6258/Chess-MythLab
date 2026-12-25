// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The course board: the same board, pieces, colours and highlights as the
// Specimen Board, plus what lessons need (stars to collect, squares to tap,
// marked squares and right or wrong taps). Legality comes from the lesson.

import { useState, type CSSProperties, type ReactNode } from "react";
import {
  Chessboard,
  defaultArrowOptions,
  type PieceDropHandlerArgs,
  type PositionDataType,
  type SquareHandlerArgs,
} from "react-chessboard";

import { BEST_MOVE_ARROW } from "../chessboard/SpecimenBoard";
import { squareStyles } from "../chessboard/squareStyles";
import type { Placement } from "./logic";
import type { Arrow } from "./types";

// A five-pointed star drawn as a background, so it sits under a piece like a target.
const STAR =
  "url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><polygon points='50,14 59,39 86,39 64,55 72,82 50,66 28,82 36,55 14,39 41,39' fill='%23e3a64a' stroke='%23704a0c' stroke-width='3'/></svg>\")";

const TINT = {
  mark: "rgba(51, 140, 237, 0.30)",
  hint: "rgba(79, 179, 169, 0.55)",
  good: "rgba(109, 190, 123, 0.70)",
  bad: "rgba(224, 100, 92, 0.75)",
} as const;

function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true;
}

export interface BoardProps {
  id?: string;
  placement: Placement;
  orientation: "w" | "b";
  lastMove?: [string, string] | null;
  marks?: string[];
  arrows?: Arrow[];
  stars?: string[];
  good?: string[];
  bad?: string[];
  check?: string | null;
  hintSquare?: string | null;
  canDrag?: (square: string) => boolean;
  targets?: (from: string) => string[];
  onMove?: (from: string, to: string) => void;
  onTap?: (square: string) => void;
  /** Shown over the board, such as the promotion picker. */
  overlay?: ReactNode;
  label?: string;
}

export default function Board(props: BoardProps) {
  const { placement, orientation, marks = [], arrows = [], stars = [], good = [], bad = [] } = props;
  const [selected, setSelected] = useState<string | null>(null);

  // Clear the selection when the position changes.
  const key = JSON.stringify(placement);
  const [shown, setShown] = useState(key);
  if (shown !== key) {
    setShown(key);
    setSelected(null);
  }

  const position: PositionDataType = {};
  for (const [square, piece] of Object.entries(placement)) {
    const white = piece === piece.toUpperCase();
    position[square] = { pieceType: (white ? "w" : "b") + piece.toUpperCase() };
  }

  const targets = selected && props.targets ? props.targets(selected) : [];
  const styles: Record<string, CSSProperties> = squareStyles({
    selected,
    targets,
    occupied: placement,
    lastMove: props.lastMove ? { from: props.lastMove[0], to: props.lastMove[1] } : null,
    checkSquare: props.check ?? null,
  });
  const tint = (squares: (string | null | undefined)[], colour: string) => {
    for (const s of squares) if (s) styles[s] = { ...styles[s], backgroundColor: colour };
  };
  tint(marks, TINT.mark);
  tint([props.hintSquare], TINT.hint);
  tint(good, TINT.good);
  tint(bad, TINT.bad);
  for (const s of stars) {
    const old = styles[s]?.backgroundImage;
    styles[s] = {
      ...styles[s],
      backgroundImage: old ? `${old}, ${STAR}` : STAR,
      backgroundSize: old ? "auto, 70%" : "70%",
      backgroundRepeat: "no-repeat",
      backgroundPosition: "center",
    };
  }

  const tapMode = !!props.onTap;
  const draggable = (square: string) => !!props.canDrag?.(square);

  const onSquareClick = ({ square }: SquareHandlerArgs) => {
    if (props.onTap) {
      props.onTap(square);
      return;
    }
    if (selected && targets.includes(square)) {
      props.onMove?.(selected, square);
      setSelected(null);
      return;
    }
    if (draggable(square)) setSelected(square === selected ? null : square);
    else setSelected(null);
  };

  const onPieceDrop = ({ sourceSquare, targetSquare }: PieceDropHandlerArgs): boolean => {
    if (!targetSquare || !props.targets?.(sourceSquare).includes(targetSquare)) return false;
    setSelected(null);
    props.onMove?.(sourceSquare, targetSquare);
    return true;
  };

  return (
    <div className="specimen course__board" aria-label={props.label}>
      <Chessboard
        options={{
          id: props.id ?? "course",
          position,
          boardOrientation: orientation === "w" ? "white" : "black",
          allowDragging: !tapMode && !!props.canDrag,
          canDragPiece: ({ square }) => !tapMode && !!square && draggable(square),
          onPieceDrop,
          onSquareClick,
          animationDurationInMs: prefersReducedMotion() ? 0 : 120,
          squareStyles: styles,
          arrows: arrows.map(([from, to]) => ({ startSquare: from, endSquare: to, color: BEST_MOVE_ARROW })),
          arrowOptions: { ...defaultArrowOptions, arrowWidthDenominator: 4, opacity: 0.9, arrowStartOffset: 0.25 },
          allowDrawingArrows: false,
          lightSquareStyle: { backgroundColor: "var(--board-light)" },
          darkSquareStyle: { backgroundColor: "var(--board-dark)" },
          lightSquareNotationStyle: { color: "var(--board-dark)", fontWeight: 600 },
          darkSquareNotationStyle: { color: "var(--board-light)", fontWeight: 600 },
          boardStyle: { borderRadius: "2px", boxShadow: "0 0 0 1px var(--graphite-600)" },
        }}
      />
      {props.overlay}
    </div>
  );
}
