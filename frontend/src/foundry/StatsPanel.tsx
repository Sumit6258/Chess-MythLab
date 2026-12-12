// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import type { DatasetStats } from "../types/api";
import { Histogram } from "./Histogram";
import { percent } from "./logic";

const pawns = (cp: number) => `${cp > 0 ? "+" : ""}${(cp / 100).toFixed(0)}`;

/** Dataset diversity: overview figures, distributions, dominant material signatures, quality flags. */
export function StatsPanel({ stats }: { stats: DatasetStats | null }) {
  if (!stats) return <p className="muted small">Computing statistics…</p>;
  if (stats.rows === 0) return <p className="muted small">This dataset has no positions.</p>;
  const h = stats.histograms;
  const figures: [string, string][] = [
    ["Positions", stats.rows.toLocaleString()],
    ["Games (groups)", (stats.groups ?? 0).toLocaleString()],
    [
      "Per game, mean / max",
      `${stats.positions_per_group?.mean ?? "n/a"} / ${stats.positions_per_group?.max ?? "n/a"}`,
    ],
    ["Quiet", percent(stats.quiet_share)],
    ["White to move", percent(stats.white_to_move_share)],
    ["Mean quality", stats.mean_quality?.toFixed(2) ?? "n/a"],
    ["Material signatures", (stats.distinct_signatures ?? 0).toLocaleString()],
    ["Signature evenness", stats.signature_entropy?.toFixed(2) ?? "n/a"],
  ];
  return (
    <div className="stats">
      <dl className="stats__figures">
        {figures.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd className="mono">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="muted small">
        Signature evenness is the normalised entropy of material signatures: 1 means every signature is equally common,
        values near 0 mean a few dominate.
      </p>
      {h ? (
        <div className="stats__charts">
          <Histogram title="Game phase (0 endgame, 1 opening)" bins={h.phase} total={stats.rows} />
          <Histogram title="Openness index" bins={h.openness_index} total={stats.rows} />
          <Histogram title="Quality score" bins={h.quality_score} total={stats.rows} />
          <Histogram
            title="Material balance, pawns (edges include beyond)"
            bins={h.material_balance_cp}
            total={stats.rows}
            formatEdge={pawns}
          />
        </div>
      ) : null}
      <div className="stats__lists">
        <div>
          <h3 className="stats__subtitle">Most common material</h3>
          <ol className="stats__list">
            {(stats.top_signatures ?? []).slice(0, 6).map((s) => (
              <li key={s.signature}>
                <span className="mono">{s.signature}</span>
                <span className="mono muted">{percent(s.share)}</span>
              </li>
            ))}
          </ol>
        </div>
        <div>
          <h3 className="stats__subtitle">Quality flags</h3>
          <ul className="stats__list">
            {Object.entries(stats.quality_flags ?? {}).map(([flag, count]) => (
              <li key={flag}>
                <span className="mono">{flag}</span>
                <span className="mono muted">{count.toLocaleString()}</span>
              </li>
            ))}
            {Object.keys(stats.quality_flags ?? {}).length === 0 ? <li className="muted">none</li> : null}
          </ul>
        </div>
      </div>
    </div>
  );
}
