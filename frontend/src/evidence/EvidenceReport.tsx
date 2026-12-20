// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The evidence for one experiment, laid out as the methodology asks: the
// classification with its conditions first, then the intervals against the
// ROPE, the spread of differences, the numbers, subgroups, sensitivity,
// counterexamples and what is needed to reproduce it. Used by the local lab and
// by published reports on the public site.

import { MiniBoard } from "../experiments/MiniBoard";
import { DifferenceHistogram } from "./DifferenceHistogram";
import { BAND_LABELS, CLASSIFICATION_TONE, SUBGROUP_LABELS, interval, pValue, percent, points, signed, words } from "./format";
import { IntervalChart, type IntervalRow } from "./IntervalChart";
import type { EvidenceMeta, EvidenceMethod, EvidenceResults, SubgroupCell } from "./types";

function ClassificationTag({ results }: { results: EvidenceResults }) {
  return (
    <div className="evidence-tags">
      <span className={`evidence-tag evidence-tag--${CLASSIFICATION_TONE[results.classification]}`}>{results.label}</span>
      {results.further_investigation.flag ? (
        <span className="evidence-tag evidence-tag--flag">Requires further investigation</span>
      ) : null}
    </div>
  );
}

function conditionsText(results: EvidenceResults): string {
  const ev = results.conditions.evaluator ?? {};
  const budget =
    ev.limit_type === "nodes" && ev.limit_value
      ? `${ev.limit_value.toLocaleString("en-GB")} nodes`
      : ev.limit_value
        ? `${words(ev.limit_type ?? "limit")} ${ev.limit_value}`
        : "the profile's limit";
  const threads = ev.threads === 1 ? "one thread" : ev.threads ? `${ev.threads} threads` : null;
  return [
    `${results.evidence_level}, engine belief`,
    `${ev.engine ?? "the locked engine"} at ${budget}${threads ? `, ${threads}` : ""}`,
    `${results.n_units.toLocaleString("en-GB")} units`,
  ].join("; ");
}

function rowsFor(results: EvidenceResults): IntervalRow[] {
  const rows: IntervalRow[] = results.contrasts.map((c) => ({
    key: c.id,
    label: c.primary ? `${c.id} (primary)` : c.id,
    mean: c.descriptive.mean ?? 0,
    confidence: c.confidence_interval,
    credible: [c.credible.low, c.credible.high],
    level: c.interval_level,
    note: c.decision.label.toLowerCase(),
  }));
  const budget = results.sensitivity.budget;
  if (budget.status === "run" && budget.confidence_interval && budget.credible) {
    rows.push({
      key: "budget",
      label: "C1 at 4x nodes",
      mean: budget.mean ?? 0,
      confidence: budget.confidence_interval,
      credible: [budget.credible.low, budget.credible.high],
      level: results.interval_level,
      note: budget.decision?.label.toLowerCase(),
    });
  }
  for (const [name, cells] of Object.entries(results.subgroups)) {
    for (const cell of cells) {
      if (!cell.confidence_interval || !cell.credible || cell.descriptive?.mean === undefined) continue;
      rows.push({
        key: `${name}:${cell.band}`,
        label: `C1, ${(BAND_LABELS[cell.band] ?? words(cell.band)).split(" (")[0]?.toLowerCase()} (${cell.n})`,
        mean: cell.descriptive.mean,
        confidence: cell.confidence_interval,
        credible: [cell.credible.low, cell.credible.high],
        level: cell.interval_level ?? results.secondary_interval_level,
        note: cell.decision.label.toLowerCase(),
      });
    }
  }
  return rows;
}

function SubgroupTable({ name, cells }: { name: string; cells: SubgroupCell[] }) {
  return (
    <div className="table-scroll">
      <table className="table table--compact small">
        <caption>{SUBGROUP_LABELS[name] ?? words(name)}</caption>
        <thead>
          <tr>
            <th scope="col">Band</th>
            <th scope="col">Units</th>
            <th scope="col">Mean</th>
            <th scope="col">Interval</th>
            <th scope="col">Reading</th>
            <th scope="col">p, adjusted</th>
          </tr>
        </thead>
        <tbody>
          {cells.map((cell) => (
            <tr key={cell.band}>
              <th scope="row">{BAND_LABELS[cell.band] ?? words(cell.band)}</th>
              <td className="mono">{cell.n}</td>
              <td className="mono">{signed(cell.descriptive?.mean)}</td>
              <td className="mono">{interval(cell.confidence_interval)}</td>
              <td>{cell.decision.label}</td>
              <td className="mono">{pValue(cell.p_adjusted)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function EvidenceReport({
  results,
  method,
  meta,
  armLabels,
  boardPrefix = "evidence",
}: {
  results: EvidenceResults;
  method?: EvidenceMethod | null;
  meta?: EvidenceMeta;
  armLabels: Record<string, string>;
  boardPrefix?: string;
}) {
  const primary = results.contrasts.find((c) => c.primary) ?? results.contrasts[0];
  if (!primary) return null;
  const rope = results.rope;
  const ev = results.conditions.evaluator ?? {};
  const budget = results.sensitivity.budget;
  const openness = results.sensitivity.openness_thresholds;
  const reasons = [...primary.decision.reasons, ...results.further_investigation.reasons];
  const filter = results.evaluation_filter;
  return (
    <div className="evidence">
      <section className="card evidence__headline" aria-labelledby={`${boardPrefix}-result`}>
        <h3 id={`${boardPrefix}-result`} className="card__title">
          Result
        </h3>
        <ClassificationTag results={results} />
        <p className="evidence__claim">
          {primary.label}: mean {signed(primary.descriptive.mean)} expected score ({points(primary.descriptive.mean)}),{" "}
          {percent(primary.interval_level)} interval {interval(primary.confidence_interval)}. Differences inside{" "}
          {interval(rope, 2)} count as no practical difference.
        </p>
        <p className="small muted">In tested conditions: {conditionsText(results)}.</p>
        {reasons.length ? (
          <ul className="small evidence__reasons">
            {reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        ) : null}
        <IntervalChart rows={rowsFor(results)} rope={rope} title="Intervals for each contrast, sensitivity run and subgroup" />
        {results.notes.length ? (
          <ul className="small muted evidence__notes">
            {results.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        ) : null}
      </section>

      {primary.descriptive.histogram ? (
        <section className="card" aria-labelledby={`${boardPrefix}-spread`}>
          <h3 id={`${boardPrefix}-spread`} className="card__title">
            Spread of unit differences ({primary.id})
          </h3>
          <DifferenceHistogram
            histogram={primary.descriptive.histogram}
            rope={rope}
            label={`Histogram of ${primary.id} differences`}
          />
        </section>
      ) : null}

      <section className="card" aria-labelledby={`${boardPrefix}-numbers`}>
        <h3 id={`${boardPrefix}-numbers`} className="card__title">
          Numbers
        </h3>
        <div className="table-scroll">
          <table className="table table--compact small evidence__numbers">
            <thead>
              <tr>
                <th scope="col">Contrast</th>
                <th scope="col">Mean (median)</th>
                <th scope="col">Confidence interval</th>
                <th scope="col">Credible interval</th>
                <th scope="col">Above, inside, below ROPE</th>
                <th scope="col">Sign-flip p (adjusted)</th>
                <th scope="col">Wilcoxon p</th>
                <th scope="col">d_z</th>
                <th scope="col">Centipawns</th>
                <th scope="col">Reading</th>
              </tr>
            </thead>
            <tbody>
              {results.contrasts.map((c) => (
                <tr key={c.id}>
                  <th scope="row" title={c.label}>
                    <span className="mono">{c.id}</span>
                    <span className="muted"> {c.label.split(": ")[1] ?? ""}</span>
                  </th>
                  <td className="mono">
                    {signed(c.descriptive.mean)} ({signed(c.descriptive.median)})
                  </td>
                  <td className="mono">
                    {interval(c.confidence_interval)}
                    <span className="muted"> at {percent(c.interval_level, 1)}</span>
                  </td>
                  <td className="mono">{interval([c.credible.low, c.credible.high])}</td>
                  <td className="mono">
                    {percent(c.credible.p_above_rope)} / {percent(c.credible.p_inside_rope)} / {percent(c.credible.p_below_rope)}
                  </td>
                  <td className="mono">
                    {pValue(c.sign_flip?.p)} ({pValue(c.p_adjusted)})
                  </td>
                  <td className="mono">{pValue(c.wilcoxon?.p)}</td>
                  <td className="mono">{c.descriptive.dz === null || c.descriptive.dz === undefined ? "n/a" : c.descriptive.dz.toFixed(2)}</td>
                  <td className="mono">{signed(c.mean_score_cp_difference, 1)}</td>
                  <td>{c.decision.label}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="table-scroll">
          <table className="table table--compact small">
            <caption>Arms</caption>
            <thead>
              <tr>
                <th scope="col">Arm</th>
                <th scope="col">Mean expected score</th>
                <th scope="col">Mean centipawns</th>
              </tr>
            </thead>
            <tbody>
              {results.arms.map((a) => (
                <tr key={a.id}>
                  <th scope="row">
                    <span className="mono">{a.id}</span> {a.label}
                  </th>
                  <td className="mono">{a.mean_expected_score === null ? "n/a" : a.mean_expected_score.toFixed(3)}</td>
                  <td className="mono">{signed(a.mean_score_cp, 1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="small muted">
          Scores are from the side that owns the pieces under study. Expected score is the engine&apos;s win, draw and
          loss estimate as points per game; the reading uses the confidence and credible intervals together.
          {filter?.applied
            ? ` Balanced positions only: ${filter.excluded ?? 0} of ${filter.units_before ?? 0} units were left out because the original position scored beyond ${filter.abs_eval_cp_max} centipawns or as a forced mate.`
            : ""}
        </p>
      </section>

      {Object.keys(results.subgroups).length ? (
        <section className="card" aria-labelledby={`${boardPrefix}-subgroups`}>
          <h3 id={`${boardPrefix}-subgroups`} className="card__title">
            Subgroups
          </h3>
          <p className="small muted">
            The primary contrast within each band, at {percent(results.secondary_interval_level, 1)} so that all secondary
            readings together keep the planned error rate. A band needs at least 30 units for a reading.
          </p>
          {Object.entries(results.subgroups).map(([name, cells]) => (
            <SubgroupTable key={name} name={name} cells={cells} />
          ))}
        </section>
      ) : null}

      <section className="card" aria-labelledby={`${boardPrefix}-sensitivity`}>
        <h3 id={`${boardPrefix}-sensitivity`} className="card__title">
          Sensitivity
        </h3>
        <dl className="facts">
          <dt>Four times the node budget</dt>
          <dd>
            {budget.status === "run"
              ? `${budget.decision?.label ?? ""} (mean ${signed(budget.mean)}, interval ${interval(budget.confidence_interval)}); ${budget.agrees ? "agrees with" : "differs from"} the primary reading.`
              : "Not run. A second run at four times the node limit checks whether the reading depends on search depth."}
          </dd>
          <dt>Openness thresholds plus or minus 0.1</dt>
          <dd>
            {openness?.applies
              ? "Required by the methodology for this experiment, but not implemented yet; treat the reading with that in mind."
              : "Not needed: the population does not filter on openness."}
          </dd>
          <dt>Engine games (E2)</dt>
          <dd>Not run. This result is engine belief about the positions, not engine play from them.</dd>
        </dl>
      </section>

      {results.counterexamples.length ? (
        <section className="card" aria-labelledby={`${boardPrefix}-counter`}>
          <h3 id={`${boardPrefix}-counter`} className="card__title">
            Counterexamples
          </h3>
          <p className="small muted">
            Units where {primary.id} goes against the overall direction by more than the ROPE, largest first, at most one
            per game and varied by material.
          </p>
          <div className="counterexamples">
            {results.counterexamples.map((ex) => (
              <div key={ex.pair_id} className="counterexample">
                <p className="small">
                  <span className="mono">{ex.pair_id}</span>: {signed(ex.difference)}
                  {ex.material_signature ? <span className="muted mono"> {ex.material_signature}</span> : null}
                </p>
                <div className="counterexample__boards">
                  {Object.entries(ex.arms).map(([arm, side]) =>
                    side.fen ? (
                      <MiniBoard
                        key={arm}
                        id={`${boardPrefix}-${ex.pair_id}-${arm}`}
                        fen={side.fen}
                        label={`${arm} ${side.expected_score.toFixed(3)}`}
                        caption={armLabels[arm] ?? arm}
                      />
                    ) : null,
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      <section className="card" aria-labelledby={`${boardPrefix}-repro`}>
        <h3 id={`${boardPrefix}-repro`} className="card__title">
          Reproducibility
        </h3>
        <dl className="facts small">
          {meta?.specSha256 ? (
            <>
              <dt>Plan SHA-256</dt>
              <dd className="mono">{meta.specSha256}</dd>
            </>
          ) : null}
          <dt>Engine</dt>
          <dd className="mono">
            {ev.engine ?? "n/a"}
            {ev.binary_sha256 ? `, binary SHA-256 ${ev.binary_sha256}` : ""}
          </dd>
          <dt>Search</dt>
          <dd className="mono">
            {ev.limit_type ?? "n/a"} {ev.limit_value?.toLocaleString("en-GB") ?? ""}, threads {ev.threads ?? "n/a"}, hash{" "}
            {ev.hash_mb ?? "n/a"} MB, MultiPV {ev.multipv ?? "n/a"}
          </dd>
          <dt>Win, draw and loss figures</dt>
          <dd className="mono">{(results.conditions.wdl_sources ?? []).join(", ") || "n/a"}</dd>
          {results.conditions.trials_stopped_by_time_cap ? (
            <>
              <dt>Stopped by the safety cap</dt>
              <dd className="mono">{results.conditions.trials_stopped_by_time_cap} evaluations</dd>
            </>
          ) : null}
          {method?.bootstrap ? (
            <>
              <dt>Resampling</dt>
              <dd className="mono">
                {method.bootstrap.replicates.toLocaleString("en-GB")} bootstrap, Bayesian and sign-flip draws by game, seed{" "}
                {method.seed ?? "n/a"}
              </dd>
            </>
          ) : null}
          {meta?.runId ?? results.conditions.run_id ? (
            <>
              <dt>Run</dt>
              <dd className="mono">{meta?.runId ?? results.conditions.run_id}</dd>
            </>
          ) : null}
          {meta?.analysisId ? (
            <>
              <dt>Analysis</dt>
              <dd className="mono">
                {meta.analysisId}
                {meta.analysedAt ? `, ${meta.analysedAt}` : ""}
                {meta.codeVersion ? `, code ${meta.codeVersion}` : ""}
              </dd>
            </>
          ) : null}
        </dl>
      </section>
    </div>
  );
}
