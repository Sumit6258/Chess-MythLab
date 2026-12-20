// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Local research lab: evaluate a locked experiment with its engine profile,
// optionally again at four times the node budget, analyse the stored trials
// and show the evidence. Runs and analyses are background jobs: they show
// progress here and can be cancelled and resumed.

import { useCallback, useEffect, useState } from "react";

import { EvidenceReport } from "../evidence/EvidenceReport";
import { api } from "../services/api";
import type { Experiment, ExperimentAnalysis, ExperimentRun, Job, RunsOverview } from "../types/api";
import { useJobWatch } from "./useJobWatch";

const ACTIVE = new Set(["queued", "running"]);

export function duration(seconds: number | null | undefined): string | null {
  if (seconds === null || seconds === undefined) return null;
  if (seconds < 90) return `about ${Math.max(1, Math.round(seconds))} seconds`;
  if (seconds < 90 * 60) return `about ${Math.round(seconds / 60)} minutes`;
  return `about ${(seconds / 3600).toFixed(1)} hours`;
}

function RunState({
  run,
  job,
  onCancel,
  onResume,
  busy,
}: {
  run: ExperimentRun;
  job: Job | null;
  onCancel: () => void;
  onResume: () => void;
  busy: boolean;
}) {
  const active = run.job_status !== null && ACTIVE.has(run.job_status);
  const done = job && job.id === run.job_id ? job.progress_done : run.trials;
  const percentDone = run.expected_trials ? Math.round((Math.min(done, run.expected_trials) / run.expected_trials) * 100) : 0;
  if (run.status === "complete") {
    return (
      <p className="small">
        Evaluated all {run.expected_trials.toLocaleString("en-GB")} positions
        {run.engine?.uci_id_name ? ` with ${run.engine.uci_id_name}` : ""}
        {run.finished_at ? `, finished ${run.finished_at}` : ""}.
      </p>
    );
  }
  return (
    <div className="run-state">
      <div
        className="progress"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percentDone}
        aria-label="Evaluations done"
      >
        <div className="progress__bar" style={{ width: `${percentDone}%` }} />
      </div>
      <p className="small">
        {Math.min(done, run.expected_trials).toLocaleString("en-GB")} of {run.expected_trials.toLocaleString("en-GB")}{" "}
        evaluations
        {active && job?.progress_note ? <span className="muted">, {job.progress_note}</span> : null}
        {!active ? <span className="muted">, {run.job_status ?? "stopped"}</span> : null}
      </p>
      {!active && job?.status_reason ? <p className="small muted">{job.status_reason.split("\n")[0]}</p> : null}
      {active ? (
        <button type="button" className="button" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
      ) : (
        <button type="button" className="button button--primary" disabled={busy} onClick={onResume}>
          Resume
        </button>
      )}
      {active ? null : (
        <p className="small muted">Evaluations already stored are kept; resuming adds only the missing ones.</p>
      )}
    </div>
  );
}

export function RunPanel({ experiment }: { experiment: Experiment }) {
  const [overview, setOverview] = useState<RunsOverview | null>(null);
  const [analysis, setAnalysis] = useState<ExperimentAnalysis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [watching, setWatching] = useState<string | null>(null);
  const [lastJob, setLastJob] = useState<Job | null>(null);

  const refresh = useCallback(() => {
    api
      .experimentRuns(experiment.id)
      .then((next) => {
        setOverview(next);
        const active = next.runs.find((r) => r.job_status !== null && ACTIVE.has(r.job_status));
        if (active?.job_id) setWatching(active.job_id);
        if (next.analysis) {
          api
            .experimentAnalysis(experiment.id)
            .then(setAnalysis)
            .catch((err: unknown) => setError((err as Error).message));
        }
      })
      .catch((err: unknown) => setError((err as Error).message));
  }, [experiment.id]);
  useEffect(refresh, [refresh]);

  const finished = useCallback(
    (job: Job) => {
      setWatching(null);
      setLastJob(job);
      if (job.status !== "completed" && job.status !== "cancelled") {
        setError(job.status_reason?.split("\n")[0] ?? `The job ended as ${job.status}.`);
      }
      refresh();
    },
    [refresh],
  );
  const job = useJobWatch(watching, finished);

  const act = (promise: Promise<{ job_id: string } | Job>) => {
    setBusy(true);
    setError(null);
    promise
      .then((res) => {
        if ("job_id" in res) setWatching(res.job_id);
        refresh();
      })
      .catch((err: unknown) => setError((err as Error).message))
      .finally(() => setBusy(false));
  };

  if (!overview) {
    return (
      <div className="card">
        <h2 className="card__title">Evaluation</h2>
        {error ? (
          <p className="error-text" role="alert">
            {error}
          </p>
        ) : (
          <p className="muted small">Loading…</p>
        )}
      </div>
    );
  }

  const primary = overview.runs.find((r) => r.purpose === "primary") ?? null;
  const budget = overview.runs.find((r) => r.purpose === "sensitivity_budget") ?? null;
  const readiness = overview.primary_readiness;
  const anyActive = overview.runs.some((r) => r.job_status !== null && ACTIVE.has(r.job_status)) || watching !== null;
  const arms = experiment.spec?.arms ?? [];
  const evaluations = experiment.unit_count * arms.length;
  const jobFor = (run: ExperimentRun) => (job && job.id === run.job_id ? job : lastJob && lastJob.id === run.job_id ? lastJob : null);
  const profile = readiness?.profile;
  const usable = overview.budget_candidates.filter((c) => c.usable);

  return (
    <>
      <div className="card">
        <h2 className="card__title">Evaluation</h2>
        <p className="muted small">
          Each of the {experiment.unit_count.toLocaleString("en-GB")} units is evaluated in every arm, {evaluations.toLocaleString("en-GB")}{" "}
          engine searches in all, with the profile locked into the experiment. Every search starts from a cleared engine
          state, and each result is stored once.
        </p>
        {primary ? (
          <RunState
            run={primary}
            job={jobFor(primary)}
            busy={busy}
            onCancel={() => primary.job_id && act(api.cancelJob(primary.job_id))}
            onResume={() => act(api.startRun(experiment.id, { purpose: "primary" }))}
          />
        ) : readiness?.ready ? (
          <>
            <p className="small">
              {readiness.engine?.uci_id_name}
              {profile ? `, ${profile.limit_value.toLocaleString("en-GB")} ${profile.limit_type} per search, ${profile.threads} thread` : ""}
              {profile && profile.threads !== 1 ? "s" : ""}.{" "}
              {duration(readiness.estimate_seconds)
                ? `Estimated time: ${duration(readiness.estimate_seconds)}, from the engine's latest benchmark.`
                : "Run a benchmark on the Engines page for a time estimate."}
            </p>
            <button
              type="button"
              className="button button--primary"
              disabled={busy || anyActive}
              onClick={() => act(api.startRun(experiment.id, { purpose: "primary" }))}
            >
              Start evaluation
            </button>
          </>
        ) : (
          <p className="notice small">
            {readiness?.reason ?? "This experiment cannot be evaluated yet."}{" "}
            <a href="#/engines">Open the Engines page</a>
          </p>
        )}
        {error ? (
          <p className="error-text" role="alert">
            {error}
          </p>
        ) : null}
      </div>

      {primary?.status === "complete" ? (
        <div className="card">
          <h2 className="card__title">Budget sensitivity</h2>
          <p className="muted small">
            Optional: the same positions at four times the node limit. If the reading changes, the result is flagged for
            further investigation.
          </p>
          {budget ? (
            <RunState
              run={budget}
              job={jobFor(budget)}
              busy={busy}
              onCancel={() => budget.job_id && act(api.cancelJob(budget.job_id))}
              onResume={() => act(api.startRun(experiment.id, { purpose: "sensitivity_budget", profile_id: budget.engine_profile_id }))}
            />
          ) : usable.length ? (
            <div className="field-row">
              {usable.map((c) => (
                <button
                  key={c.profile_id}
                  type="button"
                  className="button"
                  disabled={busy || anyActive}
                  onClick={() => act(api.startRun(experiment.id, { purpose: "sensitivity_budget", profile_id: c.profile_id }))}
                >
                  Run with {c.name} ({c.limit_value.toLocaleString("en-GB")} nodes)
                </button>
              ))}
            </div>
          ) : overview.budget_candidates.length ? (
            <p className="small muted">
              {overview.budget_candidates[0]?.name}: {overview.budget_candidates[0]?.reason}
            </p>
          ) : (
            <p className="small muted">
              Needs a profile identical to the experiment&apos;s but with four times its node limit, and a passed
              determinism check. Create one on the <a href="#/engines">Engines page</a>.
            </p>
          )}
        </div>
      ) : null}

      {primary?.status === "complete" ? (
        <div className="card">
          <div className="card__head">
            <h2 className="card__title">Evidence</h2>
            <button
              type="button"
              className="button"
              disabled={busy || anyActive}
              onClick={() => act(api.analyseExperiment(experiment.id))}
            >
              {watching && !overview.runs.some((r) => r.job_id === watching)
                ? `Analysing… ${job?.progress_percent ?? 0}%`
                : overview.analysis
                  ? "Analyse again"
                  : "Analyse"}
            </button>
          </div>
          {!overview.analysis ? (
            <p className="muted small">
              The analysis computes the intervals, tests and classification exactly as the methodology describes and
              stores them with the method and seeds.
            </p>
          ) : null}
          {overview.analysis && budget?.status === "complete" && !overview.analysis.sensitivity_run_id ? (
            <p className="notice small">The budget sensitivity run finished after this analysis. Analyse again to include it.</p>
          ) : null}
        </div>
      ) : null}

      {analysis ? (
        <EvidenceReport
          results={analysis.results}
          method={analysis.method}
          meta={{
            analysisId: analysis.id,
            runId: analysis.run_id,
            sensitivityRunId: analysis.sensitivity_run_id,
            analysedAt: analysis.created_at,
            codeVersion: analysis.code_version,
            specSha256: experiment.spec_sha256,
          }}
          armLabels={Object.fromEntries(arms.map((a) => [a.id, a.label]))}
          boardPrefix={`local-${experiment.id}`}
        />
      ) : null}
    </>
  );
}
