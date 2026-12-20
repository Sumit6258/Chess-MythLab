// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Intervals against the region of practical equivalence (ROPE): one row per
// contrast, sensitivity run or subgroup, with the confidence interval (blue,
// above) and the credible interval (orange, below) around the mean. Hovering a
// row, or focusing it with the keyboard, shows its numbers; the table under
// the chart has the same numbers for screen readers and print.

import { useState } from "react";

import { interval, signed } from "./format";
import { useWidth } from "./useWidth";

export interface IntervalRow {
  key: string;
  label: string;
  mean: number;
  confidence: [number, number];
  credible: [number, number];
  level: number;
  /** Shown in the tooltip, for example the classification. */
  note?: string;
}

const DEFAULT_WIDTH = 680;
const RIGHT = 16;
const TOP = 34;
const ROW = 34;
const BOTTOM = 34;
const STEPS = [0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5];

export function niceTicks(low: number, high: number): number[] {
  const span = high - low || 0.01;
  const step = STEPS.find((s) => span / s <= 8) ?? 0.5;
  const ticks = [];
  for (let t = Math.ceil(low / step - 1e-9) * step; t <= high + 1e-9; t += step) {
    ticks.push(Number(t.toFixed(6)));
  }
  return ticks;
}

export function domain(rows: IntervalRow[], rope: [number, number]): [number, number] {
  const values = rows.flatMap((r) => [...r.confidence, ...r.credible, r.mean]).concat(rope, [0]);
  const low = Math.min(...values);
  const high = Math.max(...values);
  const pad = (high - low || 0.02) * 0.08;
  return [low - pad, high + pad];
}

export function IntervalChart({ rows, rope, title }: { rows: IntervalRow[]; rope: [number, number]; title: string }) {
  const [active, setActive] = useState<string | null>(null);
  const [ref, measured] = useWidth<HTMLElement>(DEFAULT_WIDTH);
  if (rows.length === 0) return null;
  const WIDTH = Math.max(300, measured);
  const LABEL_W = Math.min(210, Math.round(WIDTH * 0.36));
  const [low, high] = domain(rows, rope);
  const plotW = WIDTH - LABEL_W - RIGHT;
  const x = (v: number) => LABEL_W + ((v - low) / (high - low)) * plotW;
  const height = TOP + rows.length * ROW + BOTTOM;
  const ticks = niceTicks(low, high);
  const shown = rows.find((r) => r.key === active) ?? null;
  return (
    <figure className="interval-chart" ref={ref}>
      <div className="chart-legend" aria-hidden="true">
        <span className="chart-legend__item">
          <span className="chart-legend__swatch chart-legend__swatch--confidence" /> Confidence interval (bootstrap)
        </span>
        <span className="chart-legend__item">
          <span className="chart-legend__swatch chart-legend__swatch--credible" /> Credible interval (Bayesian)
        </span>
        <span className="chart-legend__item">
          <span className="chart-legend__swatch chart-legend__swatch--rope" /> ROPE, no practical difference
        </span>
      </div>
      <svg
        viewBox={`0 0 ${WIDTH} ${height}`}
        className="interval-chart__svg"
        role="img"
        aria-label={`${title}. ROPE ${interval(rope, 2)}. ${rows
          .map((r) => `${r.label}: mean ${signed(r.mean)}, confidence ${interval(r.confidence)}, credible ${interval(r.credible)}`)
          .join("; ")}.`}
      >
        <rect
          x={x(rope[0])}
          y={TOP - 8}
          width={Math.max(1, x(rope[1]) - x(rope[0]))}
          height={rows.length * ROW + 8}
          className="interval-chart__rope"
        />
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={TOP - 8} y2={TOP + rows.length * ROW} className="interval-chart__grid" />
            <text x={x(t)} y={height - 12} className="chart-axis" textAnchor="middle">
              {signed(t, t !== 0 && Math.abs(t) < 0.01 ? 3 : 2)}
            </text>
          </g>
        ))}
        <line x1={x(0)} x2={x(0)} y1={TOP - 8} y2={TOP + rows.length * ROW} className="interval-chart__zero" />
        {rows.map((row, i) => {
          const y = TOP + i * ROW + ROW / 2;
          const isActive = active === row.key;
          return (
            <g
              key={row.key}
              className={`interval-chart__row${isActive ? " is-active" : ""}`}
              tabIndex={0}
              onMouseEnter={() => setActive(row.key)}
              onMouseLeave={() => setActive(null)}
              onFocus={() => setActive(row.key)}
              onBlur={() => setActive(null)}
              aria-label={`${row.label}: mean ${signed(row.mean)}`}
            >
              <rect x={0} y={y - ROW / 2} width={WIDTH} height={ROW} className="interval-chart__hit" />
              <text x={LABEL_W - 10} y={y + 4} className="chart-label" textAnchor="end">
                {row.label}
              </text>
              <line x1={x(row.confidence[0])} x2={x(row.confidence[1])} y1={y - 4} y2={y - 4} className="interval-chart__ci" />
              <line x1={x(row.credible[0])} x2={x(row.credible[1])} y1={y + 4} y2={y + 4} className="interval-chart__cri" />
              <circle cx={x(row.mean)} cy={y} r={4.5} className="interval-chart__mean" />
            </g>
          );
        })}
        <text x={LABEL_W} y={14} className="chart-axis">
          Difference in expected score
        </text>
      </svg>
      <div className="chart-tooltip small" role="status" aria-live="polite">
        {shown ? (
          <>
            <strong>{shown.label}</strong>: mean {signed(shown.mean)}; {Math.round(shown.level * 1000) / 10}% confidence{" "}
            {interval(shown.confidence)}; credible {interval(shown.credible)}
            {shown.note ? <>; {shown.note}</> : null}
          </>
        ) : (
          <span className="muted">Point at or tab to a row for its numbers.</span>
        )}
      </div>
    </figure>
  );
}
