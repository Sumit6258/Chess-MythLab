// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import type { FeaturesResponse, SideFeatures } from "../types/api";

const ROWS: { label: string; get: (s: SideFeatures) => string | number }[] = [
  { label: "Material (points)", get: (s) => s.material_points },
  { label: "Bishop pair", get: (s) => (s.bishop_pair ? "yes" : "no") },
  { label: "Isolated pawns", get: (s) => s.isolated_pawns },
  { label: "Doubled pawns", get: (s) => s.doubled_pawns },
  { label: "Passed pawns", get: (s) => s.passed_pawns },
  { label: "Pawn islands", get: (s) => s.pawn_islands },
  { label: "Half-open files", get: (s) => s.half_open_files },
  { label: "Mobility (pseudo-legal)", get: (s) => s.mobility },
  { label: "King zone squares attacked", get: (s) => s.king_ring_attacked },
];

/** Feature card for the position on the board. Values come straight from the API. */
export function FeaturesCard({ data }: { data: FeaturesResponse | null }) {
  if (!data) return <p className="muted">Computing features…</p>;
  const f = data.features;
  return (
    <div className="features">
      <dl className="features__summary">
        <div>
          <dt>Position ID</dt>
          <dd className="mono">{data.position_id}</dd>
        </div>
        <div>
          <dt>Material</dt>
          <dd className="mono">{f.material_signature}</dd>
        </div>
        <div>
          <dt>Balance</dt>
          <dd className="mono">
            {f.material_balance_cp > 0 ? "+" : ""}
            {f.material_balance_cp / 100} points (White minus Black)
          </dd>
        </div>
        <div>
          <dt>Phase</dt>
          <dd className="mono">{f.phase.toFixed(2)}</dd>
        </div>
        <div>
          <dt>Openness index</dt>
          <dd className="mono">{f.openness_index.toFixed(2)}</dd>
        </div>
        <div>
          <dt>Files open / half-open / locked pairs</dt>
          <dd className="mono">
            {f.open_files} / {f.half_open_files_one_side} / {f.locked_pawn_pairs}
          </dd>
        </div>
      </dl>
      <table className="table">
        <thead>
          <tr>
            <th scope="col">Feature</th>
            <th scope="col">White</th>
            <th scope="col">Black</th>
          </tr>
        </thead>
        <tbody>
          {ROWS.map((row) => (
            <tr key={row.label}>
              <th scope="row">{row.label}</th>
              <td className="mono">{row.get(f.white)}</td>
              <td className="mono">{row.get(f.black)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted small">Feature definitions version {f.feature_version}.</p>
    </div>
  );
}
