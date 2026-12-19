// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import type { PlayedMove } from "../types/api";
import { moveRows } from "./game";

/** A review mark on a move: its symbol and what it means, for the move's accessible name. */
export interface MoveMark {
  symbol: string;
  label: string;
  kind: string;
}

interface Props {
  moves: PlayedMove[];
  startFen: string;
  cursor: number;
  onSelect: (ply: number) => void;
  marks?: Record<number, MoveMark>;
}

/** Numbered SAN move list. Clicking a move shows the position after it. */
export function MoveList({ moves, startFen, cursor, onSelect, marks = {} }: Props) {
  if (moves.length === 0) {
    return <p className="muted">No moves yet. Drag a piece or click a piece, then a square.</p>;
  }
  const cell = (move: PlayedMove | undefined) =>
    move ? (
      <button
        type="button"
        className={`move${move.ply === cursor ? " move--current" : ""}`}
        aria-current={move.ply === cursor ? "step" : undefined}
        aria-label={marks[move.ply] ? `${move.san}, ${marks[move.ply]?.label}` : undefined}
        title={marks[move.ply] ? `${move.san}: ${marks[move.ply]?.label}` : undefined}
        onClick={() => onSelect(move.ply)}
      >
        {move.san}
        {marks[move.ply] ? (
          <span className={`mark-chip mark-chip--${marks[move.ply]?.kind}`} aria-hidden="true">
            {marks[move.ply]?.symbol}
          </span>
        ) : null}
      </button>
    ) : (
      <span className="move move--empty">{"…"}</span>
    );
  return (
    <ol className="movelist" aria-label="Move list">
      {moveRows(moves, startFen).map((row) => (
        <li key={row.number} className="movelist__row">
          <span className="movelist__number">{row.number}.</span>
          {cell(row.white)}
          {row.black || row.white ? cell(row.black) : null}
        </li>
      ))}
    </ol>
  );
}
