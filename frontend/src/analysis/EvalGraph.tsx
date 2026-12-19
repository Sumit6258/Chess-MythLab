// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The evaluation graph: White's expected score after every move, from Black
// winning at the bottom to White winning at the top. Marks show inaccuracies,
// mistakes and blunders (also told apart by size and symbol), and a ring shows
// a missed win or mate. Hover or focus reads a move; click or arrow keys go to it.

import { type KeyboardEvent, type PointerEvent, useRef, useState } from "react";

import { LABELS, SYMBOLS, moveNumber, positionText } from "./format";
import type { GameReview, MoveReview } from "./review";

const WIDTH = 640;
const HEIGHT = 160;
const PAD = { top: 10, right: 8, bottom: 18, left: 8 };
const RADIUS: Record<string, number> = { inaccuracy: 4, mistake: 5, blunder: 6 };

interface Props {
  review: GameReview;
  cursor: number;
  onSelect: (ply: number) => void;
}

export function EvalGraph({ review, cursor, onSelect }: Props) {
  const [hover, setHover] = useState<number | null>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const last = review.positions.length - 1;
  const plotW = WIDTH - PAD.left - PAD.right;
  const plotH = HEIGHT - PAD.top - PAD.bottom;
  const x = (ply: number) => PAD.left + (last === 0 ? plotW / 2 : (ply / last) * plotW);
  const y = (white: number) => PAD.top + (1 - white) * plotH;
  const mid = y(0.5);

  // Separate runs where positions are analysed, so a gap shows what is still to come.
  const runs: { ply: number; white: number }[][] = [];
  let run: { ply: number; white: number }[] = [];
  for (const position of review.positions) {
    if (position.white === null) {
      if (run.length) runs.push(run);
      run = [];
    } else {
      run.push({ ply: position.ply, white: position.white });
    }
  }
  if (run.length) runs.push(run);

  const line = (points: { ply: number; white: number }[]) =>
    points.map((p, i) => `${i ? "L" : "M"}${x(p.ply).toFixed(1)},${y(p.white).toFixed(1)}`).join("");
  const area = (points: { ply: number; white: number }[]) => {
    const first = points[0];
    const end = points[points.length - 1];
    if (!first || !end) return "";
    return `${line(points)}L${x(end.ply).toFixed(1)},${(PAD.top + plotH).toFixed(1)}L${x(first.ply).toFixed(1)},${(PAD.top + plotH).toFixed(1)}Z`;
  };

  const byPly = new Map<number, MoveReview>(review.moves.map((m) => [m.ply, m]));
  const plyAt = (clientX: number) => {
    const box = svgRef.current?.getBoundingClientRect();
    if (!box || box.width === 0) return 0;
    const fraction = ((clientX - box.left) / box.width) * WIDTH;
    return Math.max(0, Math.min(last, Math.round(((fraction - PAD.left) / plotW) * last)));
  };

  const shown = hover ?? cursor;
  const position = review.positions[shown];
  const move = byPly.get(shown);
  const readout = position
    ? `${shown === 0 ? "Start" : `${moveNumber(review.positions[shown - 1] ?? position)} ${move?.san ?? ""}`.trim()}: ${positionText(position)}${
        move && SYMBOLS[move.classification] ? `, ${LABELS[move.classification].toLowerCase()}` : ""
      }${move?.missed ? `, missed ${move.missed === "mate" ? "a mate" : "a win"}` : ""}`
    : "";

  const onKeyDown = (event: KeyboardEvent<SVGSVGElement>) => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (step !== undefined) onSelect(Math.max(0, Math.min(last, cursor + step)));
    else if (event.key === "Home") onSelect(0);
    else if (event.key === "End") onSelect(last);
    else return;
    event.preventDefault();
  };

  return (
    <figure className="evalgraph">
      <p className="evalgraph__hint small">Hover over or tap the graph to see a move; click or tap to open its details below.</p>
      <div className="evalgraph__frame">
        <svg
          ref={svgRef}
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          className="evalgraph__svg"
          role="slider"
          tabIndex={0}
          aria-label="Evaluation graph. Arrow keys move through the game."
          aria-valuemin={0}
          aria-valuemax={last}
          aria-valuenow={cursor}
          aria-valuetext={readout}
          onPointerMove={(e: PointerEvent<SVGSVGElement>) => setHover(plyAt(e.clientX))}
          onPointerLeave={() => setHover(null)}
          onClick={(e) => onSelect(plyAt(e.clientX))}
          onKeyDown={onKeyDown}
        >
          <rect x={PAD.left} y={PAD.top} width={plotW} height={plotH} className="evalgraph__plot" />
          {runs.map((points) => (
            <path key={`a${points[0]?.ply}`} d={area(points)} className="evalgraph__area" />
          ))}
          <line x1={PAD.left} x2={PAD.left + plotW} y1={mid} y2={mid} className="evalgraph__equal" />
          {runs.map((points) => (
            <path key={`l${points[0]?.ply}`} d={line(points)} className="evalgraph__line" vectorEffect="non-scaling-stroke" />
          ))}
          <line x1={x(shown)} x2={x(shown)} y1={PAD.top} y2={PAD.top + plotH} className="evalgraph__cursor" vectorEffect="non-scaling-stroke" />
          {review.moves.map((m) => {
            const p = review.positions[m.ply];
            if (!p || p.white === null) return null;
            const r = RADIUS[m.classification];
            return (
              <g key={m.ply}>
                {m.missed ? <circle cx={x(m.ply)} cy={y(p.white)} r={8} className="evalgraph__missed" vectorEffect="non-scaling-stroke" /> : null}
                {r ? <circle cx={x(m.ply)} cy={y(p.white)} r={r} className={`evalgraph__mark evalgraph__mark--${m.classification}`} /> : null}
              </g>
            );
          })}
        </svg>
        <span className="evalgraph__axis evalgraph__axis--top">White winning</span>
        <span className="evalgraph__axis evalgraph__axis--equal">Equal</span>
        <span className="evalgraph__axis evalgraph__axis--bottom">Black winning</span>
      </div>
      <figcaption className="evalgraph__readout" aria-live="polite">
        {readout}
      </figcaption>
      <ul className="evalgraph__legend" aria-label="Marks on the graph">
        {(["inaccuracy", "mistake", "blunder"] as const).map((c) => (
          <li key={c}>
            <span className={`evalgraph__swatch evalgraph__swatch--${c}`} aria-hidden="true" />
            {SYMBOLS[c]} {LABELS[c]}
          </li>
        ))}
        <li>
          <span className="evalgraph__swatch evalgraph__swatch--missed" aria-hidden="true" />
          Missed win or mate
        </li>
      </ul>
    </figure>
  );
}
