// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { api } from "../services/api";
import type { Experiment } from "../types/api";
import { shortSha } from "./logic";

function filterText(value: unknown): string {
  if (value && typeof value === "object") {
    const v = value as Record<string, unknown>;
    if (v.exactly && typeof v.exactly === "object") {
      const counts = Object.entries(v.exactly as Record<string, number>).map(([piece, n]) => `${n} ${piece}`);
      return `exactly ${counts.join(", ")}`;
    }
    if ("min" in v || "max" in v) {
      return [v.min !== undefined ? `≥ ${String(v.min)}` : null, v.max !== undefined ? `≤ ${String(v.max)}` : null]
        .filter(Boolean)
        .join(" and ");
    }
    return JSON.stringify(value);
  }
  return String(value);
}

/** What is being claimed, on which positions, compared how. */
export function SpecSummary({ experiment }: { experiment: Experiment }) {
  const spec = experiment.spec;
  if (!spec) return null;
  return (
    <div className="card">
      <div className="card__head">
        <h2 className="card__title">
          {experiment.title} <span className="muted mono small">{experiment.id}</span>
        </h2>
        <a className="button button--small" href={api.experimentSpecUrl(experiment.id)} download>
          Spec JSON
        </a>
      </div>
      {spec.question ? <p className="question">{spec.question}</p> : null}
      <dl className="facts">
        <dt>Claim</dt>
        <dd>{spec.claim.statement}</dd>
        <dt>Compare</dt>
        <dd className="mono">
          {spec.claim.compare[0]} vs {spec.claim.compare[1]} ({spec.claim.direction})
        </dd>
        <dt>Arms</dt>
        <dd>{spec.arms.map((a) => `${a.id}: ${a.label}`).join(" · ")}</dd>
        <dt>Datasets</dt>
        <dd className="mono">{spec.population.datasets.join(", ")}</dd>
        <dt>Origins</dt>
        <dd className="mono">{spec.population.origin.join(", ")}</dd>
        <dt>Filters</dt>
        <dd>
          <ul className="plain small">
            {Object.entries(spec.population.filters).map(([name, value]) => (
              <li key={name}>
                <span className="mono">{name}</span> {filterText(value)}
              </li>
            ))}
          </ul>
        </dd>
        <dt>Checks</dt>
        <dd className="mono small">{spec.population.constructed_position_checks.join(", ")}</dd>
        <dt>Evaluator</dt>
        <dd className="mono">{spec.evaluator.engine_profile_id}</dd>
        <dt>Sample</dt>
        <dd className="mono">
          {spec.sample.n_units.toLocaleString()} units · seed {spec.sample.seed} · ≤{spec.sample.max_units_per_group}{" "}
          per game
        </dd>
        <dt>Decision</dt>
        <dd className="mono">
          {Math.round(spec.decision.interval * 100)}% interval · ROPE [{spec.decision.rope[0]}, {spec.decision.rope[1]}]
          · min {spec.decision.min_units.toLocaleString()} units
        </dd>
        <dt>Template</dt>
        <dd className="mono">
          {spec.template} v{spec.template_version}
        </dd>
        {experiment.status === "locked" ? (
          <>
            <dt>Spec SHA-256</dt>
            <dd className="mono" title={experiment.spec_sha256 ?? ""}>
              {shortSha(experiment.spec_sha256)}
            </dd>
          </>
        ) : null}
      </dl>
    </div>
  );
}
