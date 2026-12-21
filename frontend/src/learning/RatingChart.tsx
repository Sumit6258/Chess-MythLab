// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The puzzle rating after each rated attempt: one line, a recessive grid, and
// a crosshair with the value under the pointer. A table of the latest values
// sits under it for screen readers and for reading exact numbers.

import { useMemo, useState } from "react";

import { useWidth } from "../evidence/useWidth";
import type { RatingPoint } from "./stats";

const HEIGHT = 220;
const PAD = { top: 12, right: 16, bottom: 28, left: 44 };

function niceStep(span: number): number {
  const raw = span / 4;
  const pow = 10 ** Math.floor(Math.log10(Math.max(raw, 1)));
  return [1, 2, 5, 10].map((m) => m * pow).find((s) => s >= raw) ?? 10 * pow;
}

export function RatingChart({ history }: { history: RatingPoint[] }) {
  const [ref, width] = useWidth<HTMLDivElement>(640);
  const [hover, setHover] = useState<number | null>(null);
  const points = useMemo(() => [{ at: 0, rating: 1500 }, ...history], [history]);

  const ratings = points.map((p) => p.rating);
  const step = niceStep(Math.max(...ratings) - Math.min(...ratings) || 100);
  const low = Math.floor((Math.min(...ratings) - step / 2) / step) * step;
  const high = Math.ceil((Math.max(...ratings) + step / 2) / step) * step;
  const plotW = Math.max(width - PAD.left - PAD.right, 50);
  const plotH = HEIGHT - PAD.top - PAD.bottom;
  const x = (i: number) => PAD.left + (points.length === 1 ? plotW / 2 : (i / (points.length - 1)) * plotW);
  const y = (r: number) => PAD.top + (1 - (r - low) / (high - low)) * plotH;
  const ticks: number[] = [];
  for (let t = low; t <= high + 0.001; t += step) ticks.push(t);
  const path = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.rating).toFixed(1)}`).join("");

  const onMove = (event: React.PointerEvent<SVGRectElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const ratio = (event.clientX - box.left) / box.width;
    setHover(Math.max(0, Math.min(points.length - 1, Math.round(ratio * (points.length - 1)))));
  };
  const shown = hover !== null ? points[hover] : null;
  const latest = history.slice(-10).reverse();

  return (
    <div className="rating-chart" ref={ref}>
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-label={`Puzzle rating over ${history.length} rated puzzles, from 1500 to ${Math.round(points.at(-1)?.rating ?? 1500)}.`}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line className="rating-chart__grid" x1={PAD.left} x2={PAD.left + plotW} y1={y(t)} y2={y(t)} />
            <text className="rating-chart__tick" x={PAD.left - 8} y={y(t)} textAnchor="end" dominantBaseline="middle">
              {t}
            </text>
          </g>
        ))}
        <text className="rating-chart__tick" x={PAD.left} y={HEIGHT - 8}>
          Start
        </text>
        <text className="rating-chart__tick" x={PAD.left + plotW} y={HEIGHT - 8} textAnchor="end">
          {history.length} rated
        </text>
        <path className="rating-chart__line" d={path} />
        {shown && hover !== null ? (
          <g>
            <line className="rating-chart__cross" x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={PAD.top + plotH} />
            <circle className="rating-chart__dot" cx={x(hover)} cy={y(shown.rating)} r={4.5} />
            <text
              className="rating-chart__label"
              x={Math.min(Math.max(x(hover), PAD.left + 40), PAD.left + plotW - 40)}
              y={PAD.top + 12}
              textAnchor="middle"
            >
              {hover === 0 ? "Start 1500" : `${Math.round(shown.rating)} after ${hover}`}
            </text>
          </g>
        ) : null}
        <rect
          className="rating-chart__hit"
          x={PAD.left}
          y={PAD.top}
          width={plotW}
          height={plotH}
          onPointerMove={onMove}
          onPointerLeave={() => setHover(null)}
        />
      </svg>
      {latest.length ? (
        <details className="rating-chart__table">
          <summary className="small">Latest values</summary>
          <table className="table small">
            <thead>
              <tr>
                <th scope="col">Date</th>
                <th scope="col">Rating</th>
              </tr>
            </thead>
            <tbody>
              {latest.map((p) => (
                <tr key={p.at}>
                  <td>{new Date(p.at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}</td>
                  <td>{Math.round(p.rating)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      ) : null}
    </div>
  );
}
