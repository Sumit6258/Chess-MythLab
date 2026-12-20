// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Experiments on the public static site: the locked experiments listed in the
// published research catalogue, as read-only reports. Experiments are designed,
// locked and evaluated in the local research lab. A report shows only what was
// actually done: an experiment that has not been measured says so and carries
// no result.

import { useEffect, useState } from "react";

import { EvidenceReport } from "../evidence/EvidenceReport";
import { CLASSIFICATION_TONE } from "../evidence/format";
import { MiniBoard } from "../experiments/MiniBoard";
import { type CatalogueExperiment, type ExperimentReport, loadReport } from "../research/catalogue";
import { formatDate, useCatalogue } from "./PublishedDataPage";

const reportLink = (id: string) => `#/experiments?report=${encodeURIComponent(id)}`;

function words(value: string): string {
  return value.replaceAll("_", " ");
}

function percent(value: number | undefined): string {
  return value === undefined ? "Not recorded" : `${Math.round(value * 100)}%`;
}

function ReportView({ report, names }: { report: ExperimentReport; names: Record<string, string> }) {
  const firstPair = report.positions.length ? report.positions.filter((p) => p.pair_id === report.positions[0]?.pair_id) : [];
  const labels = Object.fromEntries(report.arms.map((a) => [a.id, a.label]));
  const lock = report.lock_report;
  const rejected = Object.entries(lock.rejected ?? {});
  return (
    <article className="card" aria-labelledby="report-title">
      <div className="card__head">
        <h2 id="report-title" className="card__title">
          {report.title}
        </h2>
        {report.results ? (
          <span className={`status-tag status-tag--${CLASSIFICATION_TONE[report.results.classification]}`}>Evaluated</span>
        ) : (
          <span className="status-tag status-tag--partial">Awaiting evaluation</span>
        )}
      </div>
      <p className="question">{report.question}</p>
      {report.claim.statement ? <p className="small">Claim under test: {report.claim.statement}.</p> : null}
      {report.results ? (
        <p className="small muted">
          The plan and the positions were locked on {formatDate(report.locked_at)}, before any of them was evaluated. The
          result below comes from the analysis of {formatDate(report.analysis?.created_at ?? null)}, published as stored.
        </p>
      ) : (
        <p className="small muted">
          The plan and the positions below were locked on {formatDate(report.locked_at)}. Measured results will appear
          here once the locked positions have been evaluated with the engine named below; nothing is shown before then.
        </p>
      )}
      {report.results ? (
        <EvidenceReport
          results={report.results}
          method={report.method}
          meta={{
            analysisId: report.analysis?.id,
            runId: report.analysis?.run_id,
            sensitivityRunId: report.analysis?.sensitivity_run_id,
            analysedAt: report.analysis?.created_at,
            codeVersion: report.analysis?.code_version,
            specSha256: report.spec_sha256,
          }}
          armLabels={labels}
          boardPrefix={`report-${report.id}`}
        />
      ) : null}

      <h3 className="section__subtitle">What is compared</h3>
      <ul className="published__arms">
        {report.arms.map((arm) => (
          <li key={arm.id}>
            <span className="mono">{arm.id}</span> {arm.label}
          </li>
        ))}
      </ul>
      {firstPair.length ? (
        <div className="published__pair">
          {firstPair.map((p) => (
            <MiniBoard key={`${p.pair_id}-${p.arm}`} id={`pair-${p.arm}`} fen={p.fen} label={p.arm} caption={labels[p.arm] ?? p.arm} />
          ))}
        </div>
      ) : null}
      {firstPair.length ? <p className="small muted">The first matched unit of {report.unit_count.toLocaleString("en-GB")}.</p> : null}

      <h3 className="section__subtitle">Plan</h3>
      <dl className="facts">
        <dt>Design</dt>
        <dd>{report.design ? words(report.design) : "Not recorded"}</dd>
        <dt>Template</dt>
        <dd>
          {words(report.template.id)}, version {report.template.version}
        </dd>
        <dt>Primary measure</dt>
        <dd>{report.metric.primary ? words(report.metric.primary) : "Not recorded"}</dd>
        <dt>Matched units</dt>
        <dd>
          {report.unit_count.toLocaleString("en-GB")}
          {lock.units_requested !== undefined ? ` (${lock.units_requested.toLocaleString("en-GB")} requested)` : ""}
        </dd>
        <dt>Interval</dt>
        <dd>{percent(report.decision.interval)}</dd>
        {report.decision.rope ? (
          <>
            <dt>Practical equivalence</dt>
            <dd>
              {report.decision.rope[0]} to {report.decision.rope[1]} expected score
            </dd>
          </>
        ) : null}
        <dt>Datasets</dt>
        <dd>
          {report.population.datasets.map((id, i) => (
            <span key={id}>
              {i ? ", " : ""}
              <a href="#/foundry">{names[id] ?? id}</a>
            </span>
          ))}
        </dd>
        <dt>Evaluator</dt>
        <dd>{report.evaluator.engine ? `${report.evaluator.engine}${report.evaluator.profile ? `, profile ${report.evaluator.profile}` : ""}` : "Not recorded"}</dd>
        <dt>Sampling seed</dt>
        <dd className="mono">{report.sample.seed ?? "Not recorded"}</dd>
        <dt>Plan SHA-256</dt>
        <dd className="mono">{report.spec_sha256 ?? "Not recorded"}</dd>
        <dt>Experiment ID</dt>
        <dd className="mono">{report.id}</dd>
      </dl>

      {lock.candidates_examined !== undefined ? (
        <>
          <h3 className="section__subtitle">How the positions were chosen</h3>
          <p className="small">
            {lock.candidates_examined.toLocaleString("en-GB")} candidate positions were examined to draw{" "}
            {(lock.units_drawn ?? report.unit_count).toLocaleString("en-GB")} matched units.
            {lock.exhausted_population ? " Every eligible position was used." : ""}
          </p>
          {rejected.length ? (
            <ul className="small muted">
              {rejected.map(([reason, count]) => (
                <li key={reason}>
                  {count.toLocaleString("en-GB")} rejected: {words(reason)}
                </li>
              ))}
            </ul>
          ) : null}
        </>
      ) : null}
    </article>
  );
}

function ExperimentRow({ experiment, active }: { experiment: CatalogueExperiment; active: boolean }) {
  return (
    <li className="questions__row">
      <div>
        <p className="questions__question">{experiment.title}</p>
        <p className="small muted">
          {experiment.unit_count.toLocaleString("en-GB")} matched units, locked {formatDate(experiment.locked_at)}
        </p>
        {experiment.status === "evaluated" && experiment.classification && experiment.label ? (
          <p className="small">
            <span className={`status-tag status-tag--${CLASSIFICATION_TONE[experiment.classification]}`}>{experiment.label}</span>
            {experiment.further_investigation ? <span className="muted">, requires further investigation</span> : null}
          </p>
        ) : (
          <p className="small">
            <span className="status-tag status-tag--partial">Awaiting evaluation</span>
          </p>
        )}
      </div>
      <div className="questions__action">
        <a className="button" href={reportLink(experiment.id)} aria-current={active ? "page" : undefined}>
          Read the report
        </a>
      </div>
    </li>
  );
}

export function PublishedExperimentsPage({ reportId = null }: { reportId?: string | null }) {
  const { catalogue, error } = useCatalogue();
  const [report, setReport] = useState<ExperimentReport | null>(null);
  const [reportError, setReportError] = useState<string | null>(null);
  const names = Object.fromEntries((catalogue?.datasets ?? []).map((d) => [d.id, d.name]));
  const selected = catalogue?.experiments.find((e) => e.id === reportId) ?? null;

  useEffect(() => {
    setReport(null);
    setReportError(null);
    if (!selected) return;
    const controller = new AbortController();
    loadReport(selected.report, controller.signal)
      .then(setReport)
      .catch((err: unknown) => {
        if ((err as Error).name !== "AbortError") setReportError((err as Error).message);
      });
    return () => controller.abort();
  }, [selected?.report]);

  return (
    <div className="page page--wide">
      <header className="page__header">
        <h1 className="page__title">Experiments</h1>
      </header>
      <p className="lede">
        An experiment compares matched positions: real positions where a principle applies, and the same positions with
        only the thing the principle is about changed. The plan is locked before anything is measured, so the result
        cannot be tuned after the fact.
      </p>
      <p className="small muted">
        Experiments are designed, locked and run in the local research lab. This site publishes them read-only.
      </p>
      {error ? (
        <div className="notice notice--info" role="status">
          <p>{error}</p>
        </div>
      ) : null}
      {catalogue === null && !error ? <p className="muted">Loading the catalogue…</p> : null}
      {catalogue && catalogue.experiments.length === 0 ? (
        <div className="card intro">
          <h2 className="card__title">No experiments published yet</h2>
          <p>
            The first tests, such as whether the bishop pair is stronger than two knights, are being prepared. Each
            published experiment will show its question, the locked plan, the matched positions and, once measured, the
            evidence for or against the principle.
          </p>
        </div>
      ) : null}
      {catalogue && catalogue.experiments.length > 0 ? (
        <div className="card">
          <h2 className="card__title">Published experiments</h2>
          <ul className="questions">
            {catalogue.experiments.map((e) => (
              <ExperimentRow key={e.id} experiment={e} active={e.id === reportId} />
            ))}
          </ul>
        </div>
      ) : null}
      {reportId && catalogue && !selected ? (
        <div className="notice notice--info" role="status">
          <p>This experiment is not published.</p>
        </div>
      ) : null}
      {reportError ? (
        <div className="notice notice--info" role="status">
          <p>{reportError}</p>
        </div>
      ) : null}
      {selected && !report && !reportError ? <p className="muted">Loading the report…</p> : null}
      {report ? <ReportView report={report} names={names} /> : null}
    </div>
  );
}
