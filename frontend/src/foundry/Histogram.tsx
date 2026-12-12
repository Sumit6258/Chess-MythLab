// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Single-series histogram in plain SVG: one hue, thin bars with 2 px gaps and
// rounded data-ends on the baseline, a full-height hover target per bin with a
// tooltip, recessive axis text, and an accessible table equivalent.

import { useState } from "react";

import type { HistogramBin } from "../types/api";

interface Props {
  title: string;
  bins: HistogramBin[];
  formatEdge?: (value: number) => string;
  total: number;
}

const WIDTH = 300;
const HEIGHT = 96;
const AXIS = 16;
const GAP = 2;
const RADIUS = 3;

/** A bar path with rounded top corners and a square base on the baseline. */
export function barPath(x: number, y: number, w: number, h: number, r: number): string {
  if (h <= 0) return "";
  const rr = Math.min(r, w / 2, h);
  return `M${x},${y + h} V${y + rr} Q${x},${y} ${x + rr},${y} H${x + w - rr} Q${x + w},${y} ${x + w},${y + rr} V${y + h} Z`;
}

export function Histogram({ title, bins, formatEdge = (v) => v.toFixed(1), total }: Props) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...bins.map((b) => b.count));
  const slot = WIDTH / bins.length;
  const plot = HEIGHT - AXIS;
  const active = hover === null ? null : bins[hover];

  return (
    <figure className="histogram">
      <figcaption className="histogram__title">{title}</figcaption>
      <div className="histogram__plot">
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          role="img"
          aria-label={`${title} distribution`}
          onMouseLeave={() => setHover(null)}
        >
          <line x1={0} x2={WIDTH} y1={plot + 0.5} y2={plot + 0.5} className="histogram__axis" />
          {bins.map((bin, i) => {
            const h = (bin.count / max) * (plot - 4);
            const x = i * slot + GAP / 2;
            return (
              <g key={bin.lo}>
                <path
                  d={barPath(x, plot - h, slot - GAP, h, RADIUS)}
                  className={`histogram__bar${hover === i ? " histogram__bar--hover" : ""}`}
                />
                <rect
                  x={i * slot}
                  y={0}
                  width={slot}
                  height={plot}
                  fill="transparent"
                  onMouseEnter={() => setHover(i)}
                  onFocus={() => setHover(i)}
                  tabIndex={0}
                  aria-label={`${formatEdge(bin.lo)} to ${formatEdge(bin.hi)}: ${bin.count.toLocaleString()} positions`}
                />
              </g>
            );
          })}
          <text x={0} y={HEIGHT - 3} className="histogram__tick">
            {formatEdge(bins[0]?.lo ?? 0)}
          </text>
          <text x={WIDTH} y={HEIGHT - 3} textAnchor="end" className="histogram__tick">
            {formatEdge(bins[bins.length - 1]?.hi ?? 0)}
          </text>
        </svg>
        {active ? (
          <div
            className="histogram__tooltip"
            style={{ left: `${((hover ?? 0) + 0.5) * (100 / bins.length)}%` }}
            role="status"
          >
            <strong>{active.count.toLocaleString()}</strong> positions
            <span className="muted">
              {" "}
              {formatEdge(active.lo)} to {formatEdge(active.hi)} (
              {total ? ((active.count / total) * 100).toFixed(1) : "0"}%)
            </span>
          </div>
        ) : null}
      </div>
      <details className="histogram__table">
        <summary>Table</summary>
        <table className="table table--compact">
          <thead>
            <tr>
              <th scope="col">From</th>
              <th scope="col">To</th>
              <th scope="col">Positions</th>
            </tr>
          </thead>
          <tbody>
            {bins.map((bin) => (
              <tr key={bin.lo}>
                <td className="mono">{formatEdge(bin.lo)}</td>
                <td className="mono">{formatEdge(bin.hi)}</td>
                <td className="mono">{bin.count.toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
