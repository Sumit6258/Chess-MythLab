// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// How the unit-level differences of the primary contrast are spread, with the
// ROPE shaded and zero marked. Hovering a bar shows its range and count.

import { useState } from "react";

import { signed } from "./format";
import { useWidth } from "./useWidth";
import type { Histogram } from "./types";

const DEFAULT_WIDTH = 680;
const HEIGHT = 200;
const LEFT = 40;
const RIGHT = 12;
const TOP = 12;
const BOTTOM = 34;
const GAP = 2;

function topRounded(x: number, y: number, w: number, h: number, r: number): string {
  const rr = Math.min(r, w / 2, h);
  return `M${x},${y + h} V${y + rr} Q${x},${y} ${x + rr},${y} H${x + w - rr} Q${x + w},${y} ${x + w},${y + rr} V${y + h} Z`;
}

export function DifferenceHistogram({
  histogram,
  rope,
  label,
}: {
  histogram: Histogram;
  rope: [number, number];
  label: string;
}) {
  const [active, setActive] = useState<number | null>(null);
  const [ref, measured] = useWidth<HTMLElement>(DEFAULT_WIDTH);
  const WIDTH = Math.max(300, measured);
  const { start, width, counts } = histogram;
  if (!counts.length) return null;
  const end = start + width * counts.length;
  const low = Math.min(start, rope[0], 0);
  const high = Math.max(end, rope[1], 0);
  const plotW = WIDTH - LEFT - RIGHT;
  const plotH = HEIGHT - TOP - BOTTOM;
  const x = (v: number) => LEFT + ((v - low) / (high - low)) * plotW;
  const peak = Math.max(...counts, 1);
  const y = (n: number) => TOP + plotH - (n / peak) * plotH;
  const ticks = [low, 0, high].filter((v, i, all) => all.indexOf(v) === i);
  const summary = counts
    .map((n, i) => (n ? `${signed(start + i * width, 2)} to ${signed(start + (i + 1) * width, 2)}: ${n}` : null))
    .filter(Boolean)
    .join("; ");
  return (
    <figure className="histogram-chart" ref={ref}>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={`${label}. Units per bin: ${summary}.`}>
        <rect x={x(rope[0])} y={TOP} width={Math.max(1, x(rope[1]) - x(rope[0]))} height={plotH} className="interval-chart__rope" />
        {counts.map((n, i) => {
          const bx = x(start + i * width) + GAP / 2;
          const bw = Math.max(1, x(start + (i + 1) * width) - x(start + i * width) - GAP);
          return (
            <g key={i} onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}>
              <rect x={bx - GAP / 2} y={TOP} width={bw + GAP} height={plotH} className="interval-chart__hit" />
              {n ? (
                <path
                  d={topRounded(bx, y(n), bw, TOP + plotH - y(n), 4)}
                  className={`histogram-chart__bar${active === i ? " is-active" : ""}`}
                />
              ) : null}
            </g>
          );
        })}
        <line x1={x(0)} x2={x(0)} y1={TOP} y2={TOP + plotH} className="interval-chart__zero" />
        <line x1={LEFT} x2={WIDTH - RIGHT} y1={TOP + plotH} y2={TOP + plotH} className="interval-chart__grid" />
        {ticks.map((t) => (
          <text key={t} x={x(t)} y={HEIGHT - 12} className="chart-axis" textAnchor="middle">
            {signed(t, 2)}
          </text>
        ))}
        <text x={LEFT - 6} y={TOP + 10} className="chart-axis" textAnchor="end">
          {peak}
        </text>
        <text x={LEFT - 6} y={TOP + plotH} className="chart-axis" textAnchor="end">
          0
        </text>
      </svg>
      <div className="chart-tooltip small" role="status" aria-live="polite">
        {active !== null ? (
          <>
            {signed(start + active * width, 2)} to {signed(start + (active + 1) * width, 2)}: {counts[active]} unit
            {counts[active] === 1 ? "" : "s"}
          </>
        ) : (
          <span className="muted">Units per bin of {width.toFixed(2)} expected score; point at a bar for its count.</span>
        )}
      </div>
    </figure>
  );
}
